"""Period price series read from the snapshot.

A series is the deal-weighted median price per period of one product_key, either over the whole market or over one
seller. It uses the same definition as ana.market_* and ana.seller_week (median of the per-unit price over the deals of
the period), computed from norm.deals so that region, date and reliability filters apply uniformly."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from xray.contracts.analytics import AnalyticsContext, Freq, PriceMeasure, Scope
from xray.modules.screening.stats.common import (
    PERIOD_COLUMN,
    PRICE_COLUMN,
    DealFilter,
    deal_filter,
    duck,
    period_index,
)


@dataclass
class PeriodSeries:
    product_key: str
    seller_inn: str | None
    freq: Freq
    measure: PriceMeasure
    periods: list[date]
    price: np.ndarray  # median price per period (UZS per normalized unit), strictly positive
    deals: np.ndarray  # deals per period
    filter: DealFilter
    index: np.ndarray = field(init=False)  # calendar position of each period (gaps show as jumps)

    def __post_init__(self) -> None:
        self.index = period_index(self.periods, self.freq)

    def deal_ids(self, ctx: AnalyticsContext, periods: Sequence[date]) -> dict[date, list[str]]:
        """Deal ids behind the given periods of this series (lineage), sorted."""
        if not periods:
            return {}
        period_col = PERIOD_COLUMN[self.freq]
        price_col = PRICE_COLUMN[self.measure]
        marks = ", ".join("?" for _ in periods)
        rows = (
            duck(ctx)
            .execute(
                f"SELECT {period_col}, deal_id FROM norm.deals WHERE {self.filter.sql} AND {price_col} > 0"
                f" AND {period_col} IN ({marks}) ORDER BY 1, 2",
                [*self.filter.params, *periods],
            )
            .fetchall()
        )
        out: dict[date, list[str]] = {}
        for period, deal_id in rows:
            out.setdefault(period, []).append(str(deal_id))
        return out

    def __len__(self) -> int:
        return len(self.periods)

    @property
    def log_price(self) -> np.ndarray:
        return np.log(self.price)

    def log_returns(self) -> np.ndarray:
        """ln(p_t / p_{t-1}) between adjacent calendar periods; NaN after a gap and at the first period.

        Returns across a gap are left out: over k periods their variance is about k times larger, so mixing them
        with one-period returns would inflate the scale and flag gaps rather than moves."""
        out = np.full(len(self.price), np.nan)
        if len(self.price) > 1:
            adjacent = np.diff(self.index) <= 1
            steps = np.diff(np.log(self.price))
            out[1:] = np.where(adjacent, steps, np.nan)
        return out

    @property
    def observations(self) -> int:
        return int(self.deals.sum()) if len(self.deals) else 0


def load_series(
    ctx: AnalyticsContext,
    req: Scope,
    product_key: str,
    freq: Freq,
    measure: PriceMeasure,
    sellers: Sequence[str] = (),
    per_seller: bool = False,
) -> tuple[list[PeriodSeries], int]:
    """The market series (one) or one series per seller, plus the count of deals left out for a non-positive price.

    per_seller=False with sellers given restricts the population to those sellers (one pooled series)."""
    period = PERIOD_COLUMN[freq]
    price = PRICE_COLUMN[measure]
    flt = deal_filter(req, product_key, freq, sellers)
    con = duck(ctx)
    dropped_row = con.execute(
        f"SELECT count(*) FROM norm.deals WHERE {flt.sql} AND NOT ({price} > 0)", flt.params
    ).fetchone()
    dropped = int(dropped_row[0]) if dropped_row else 0
    if per_seller:
        rows = con.execute(
            f"SELECT seller_inn, {period}, median({price}), count(*) FROM norm.deals"
            f" WHERE {flt.sql} AND {price} > 0 GROUP BY 1, 2 ORDER BY 1, 2",
            flt.params,
        ).fetchall()
        grouped: dict[str, list[tuple[date, float, int]]] = {inn: [] for inn in sellers}
        for inn, p, value, n in rows:
            grouped.setdefault(str(inn), []).append((p, float(value), int(n)))
        out = []
        for inn, items in grouped.items():
            out.append(
                PeriodSeries(
                    product_key=product_key,
                    seller_inn=inn,
                    freq=freq,
                    measure=measure,
                    periods=[i[0] for i in items],
                    price=np.array([i[1] for i in items], dtype=float),
                    deals=np.array([i[2] for i in items], dtype=np.int64),
                    filter=deal_filter(req, product_key, freq, [inn]),
                )
            )
        return out, dropped
    rows = con.execute(
        f"SELECT {period}, median({price}), count(*) FROM norm.deals"
        f" WHERE {flt.sql} AND {price} > 0 GROUP BY 1 ORDER BY 1",
        flt.params,
    ).fetchall()
    series = PeriodSeries(
        product_key=product_key,
        seller_inn=None,
        freq=freq,
        measure=measure,
        periods=[r[0] for r in rows],
        price=np.array([float(r[1]) for r in rows], dtype=float),
        deals=np.array([int(r[2]) for r in rows], dtype=np.int64),
        filter=flt,
    )
    return [series], dropped
