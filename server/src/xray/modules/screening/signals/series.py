"""Series sources for the synchronized-pricing detectors. A source yields seller-week moves in the frame shape of
`exchange_sync.FRAME_COLUMNS`; the detector itself (`detect_weekly_sync`) never knows where they came from, so the
same production code screens the exchange registry and simulated or uploaded observations.

  RegistryWeeklySource      ana.seller_week_returns of a snapshot dataset (the exchange registry; exchange_weekly_sync
                            v2: complete weeks only up to date_to)
  ObservationWeeklySource   obs.price_observations-shaped daily rows of one data class (simulation artefacts,
                            observation uploads): per entity, product and ISO week the median observed price; a move
                            is the log change to the entity's previous observed week, valid only when that week is
                            the directly preceding one (gap 1), exactly as for the registry.

Data classes are never mixed: an observation source refuses rows of more than one data class."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any, Protocol

import numpy as np
import pandas as pd

from xray.core.errors import UnprocessableData
from xray.modules.screening.signals.exchange_sync import (
    EXPECTED_WINDOW_WEEKS,
    FRAME_COLUMNS,
    load_weekly_moves,
)

OBS_COLUMNS = ("data_class", "obs_date", "entity_id", "product_key", "price_value")


class WeeklySeriesSource(Protocol):
    def weekly_moves(
        self, product_keys: Sequence[str], date_from: date | None, date_to: date | None
    ) -> pd.DataFrame: ...


class RegistryWeeklySource:
    def __init__(self, con: Any, dataset_id: str, measure: str, region_ids: Sequence[str] = ()) -> None:
        self.con, self.dataset_id, self.measure, self.region_ids = con, dataset_id, measure, list(region_ids)

    def weekly_moves(
        self, product_keys: Sequence[str], date_from: date | None, date_to: date | None
    ) -> pd.DataFrame:
        return load_weekly_moves(
            self.con,
            self.dataset_id,
            product_keys=product_keys,
            measure=self.measure,
            date_from=date_from,
            date_to=date_to,
            region_ids=self.region_ids,
        )


class ObservationWeeklySource:
    def __init__(self, observations: pd.DataFrame) -> None:
        missing = [c for c in OBS_COLUMNS if c not in observations.columns]
        if missing:
            raise UnprocessableData(
                f"Kuzatuvlarda ustun yetishmaydi: {', '.join(missing)}", code="bad_series"
            )
        classes = observations["data_class"].dropna().unique()
        if len(classes) > 1:
            raise UnprocessableData(
                "Bir tahlilda turli ma’lumot sinflari aralashtirilmaydi.", code="mixed_data_classes"
            )
        self.observations = observations
        self.data_class = str(classes[0]) if len(classes) else None

    def weekly_moves(
        self, product_keys: Sequence[str], date_from: date | None, date_to: date | None
    ) -> pd.DataFrame:
        obs = self.observations
        if "eligible" in obs.columns:
            obs = obs[obs["eligible"].astype(bool)]
        if product_keys:
            obs = obs[obs["product_key"].isin(list(product_keys))]
        dates = pd.to_datetime(obs["obs_date"])
        if date_from is not None:
            keep = dates >= pd.Timestamp(date_from - timedelta(weeks=EXPECTED_WINDOW_WEEKS + 1))
            obs, dates = obs[keep], dates[keep]
        if date_to is not None:  # complete weeks only (exchange_weekly_sync v2): Monday + 6 days <= date_to
            monday = dates - pd.to_timedelta(dates.dt.weekday, unit="D")
            keep = monday <= pd.Timestamp(date_to - timedelta(days=6))
            obs, dates = obs[keep], dates[keep]
        if obs.empty:
            return pd.DataFrame(columns=list(FRAME_COLUMNS))
        week = (dates - pd.to_timedelta(dates.dt.weekday, unit="D")).dt.date
        weekly = (
            obs.assign(week=week.to_numpy(), price=obs["price_value"].astype(float))
            .groupby(["product_key", "entity_id", "week"], sort=True)
            .agg(price_after=("price", "median"), deals=("price", "size"))
            .reset_index()
            .rename(columns={"entity_id": "seller_inn"})
        )
        grouped = weekly.groupby(["product_key", "seller_inn"], sort=False)
        weekly["prev_week"] = grouped["week"].shift(1)
        weekly["price_before"] = grouped["price_after"].shift(1)
        gap = [
            (w - p).days // 7 if isinstance(p, date) else None
            for w, p in zip(weekly["week"], weekly["prev_week"], strict=True)
        ]
        weekly["consecutive"] = [g == 1 for g in gap]
        with np.errstate(divide="ignore", invalid="ignore"):
            lr = np.log(weekly["price_after"].to_numpy(float) / weekly["price_before"].to_numpy(float))
        weekly["lr"] = [float(v) if np.isfinite(v) else None for v in lr]
        weekly["prev_week"] = [p if isinstance(p, date) else None for p in weekly["prev_week"]]
        frame = weekly[list(FRAME_COLUMNS)].sort_values(["product_key", "week", "seller_inn"])
        return frame.reset_index(drop=True)
