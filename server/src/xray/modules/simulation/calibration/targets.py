"""Observed calibration targets, read from a snapshot's obs.* layer.

Only observed data classes are used (observed_public, observed_authorized, aggregated_observations); the organizer's
synthetic registry and simulation outputs are never a target. Every target carries its dataset ids, data class,
source references, window and sample size, and a standard error so the validation step can tell agreement from noise.

  monthly_price_growth     SIAT average market prices (price_type average_market, freq month): mean month-on-month
                           log growth across categories, per month then over months (time-clustered standard error)
                           -> inflation_annual_pct
  seasonal_amplitude       the same series: per category with >= 24 months, detrended log price regressed on the annual
                           sine and cosine; median amplitude and circular-mean peak across categories (bootstrap over
                           categories) -> seasonal_amplitude_pct, seasonal_peak_day_of_year
  exchange_daily_moves     uzex.uz published daily range (range_min/range_max, freq day): midpoint change between
                           consecutive observed days of each series; share of non-zero changes and the standard
                           deviation of non-zero changes -> wholesale_change_prob_daily, wholesale_change_sd_pct
  usd_uzs_path             CBU rates (obs.factor_observations usd_uzs): log changes per elapsed day -> fx_drift_annual_pct,
                           fx_vol_daily_pct (needs MIN_FX_RETURNS changes)
  district_dispersion      narxtahlil district averages (price_type district_average): cross-district coefficient of
                           variation per category and date with >= 3 districts; the median -> the simulated-moments step

A target with too few observations is returned with status "insufficient" and the reason; its parameter stays a
scenario assumption. Daily seller-level price-change frequency is never calibrated from these aggregates."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

OBSERVED = ("observed_public", "observed_authorized", "aggregated_observations")
MIN_GROWTH_MONTHS = 12
MIN_SEASONAL_MONTHS = 24
MIN_DAILY_MOVES = 30
MIN_FX_RETURNS = 60
MIN_DISPERSION_POINTS = 2
BOOTSTRAP = 400


@dataclass(frozen=True)
class Window:
    start: date
    end: date

    def overlaps(self, other: Window) -> bool:
        return self.start <= other.end and other.start <= self.end


@dataclass
class Target:
    name: str
    window: Window
    status: str  # ok | insufficient
    value: float | None = None
    se: float | None = None
    n: int = 0
    unit: str = ""
    dataset_ids: list[str] = field(default_factory=list)
    data_classes: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    reason: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def record(self) -> dict[str, Any]:
        out = asdict(self)
        out["window"] = {"start": self.window.start.isoformat(), "end": self.window.end.isoformat()}
        return out


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _lineage(frame: pd.DataFrame) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"dataset_ids": sorted(map(str, frame["dataset_id"].unique()))}
    out["data_classes"] = sorted(map(str, frame["data_class"].unique()))
    out["sources"] = sorted(map(str, frame["source_id"].dropna().unique()))
    return out


def _prices(con: Any, price_types: tuple[str, ...], freq: str, window: Window) -> pd.DataFrame:
    frame = con.execute(
        f"""SELECT dataset_id, data_class, source_id, entity_id, product_key, CAST(obs_date AS DATE) AS obs_date,
                   price_type, price_value
            FROM obs.price_observations
            WHERE price_type IN ({_in(price_types)}) AND freq = ? AND eligible AND price_value > 0
              AND data_class IN ({_in(OBSERVED)}) AND obs_date BETWEEN ? AND ?""",
        [freq, window.start, window.end],
    ).df()
    frame["obs_date"] = pd.to_datetime(frame["obs_date"]).dt.date
    return frame


def _months(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + b.month - a.month


def monthly_growth(con: Any, window: Window) -> Target:
    frame = _prices(con, ("average_market",), "month", window)
    target = Target("monthly_price_growth", window, "insufficient", unit="log/month")
    if frame.empty:
        target.reason = "Oylik o‘rtacha bozor narxlari (SIAT) oynada yo‘q"
        return target
    series = frame.groupby(["product_key", "obs_date"], as_index=False)["price_value"].mean()
    series = series.sort_values(["product_key", "obs_date"])
    g = series.groupby("product_key", sort=False)
    prev_date, prev_price = g["obs_date"].shift(1), g["price_value"].shift(1)
    ok = [
        isinstance(p, date) and _months(p, d) == 1 for d, p in zip(series["obs_date"], prev_date, strict=True)
    ]
    growth = series.assign(lr=np.log(series["price_value"] / prev_price))[ok]
    per_month = growth.groupby("obs_date")["lr"].mean()
    target.n = len(per_month)
    target.extra = {"categories": int(growth["product_key"].nunique()), "pairs": len(growth)}
    target.__dict__.update(_lineage(frame))
    if target.n < MIN_GROWTH_MONTHS:
        target.reason = f"{target.n} oy (kamida {MIN_GROWTH_MONTHS} kerak)"
        return target
    target.status = "ok"
    target.value = float(per_month.mean())
    target.se = float(per_month.std(ddof=1) / math.sqrt(target.n))
    return target


def seasonality(con: Any, window: Window, seed: int = 0) -> Target:
    frame = _prices(con, ("average_market",), "month", window)
    target = Target("seasonal_amplitude", window, "insufficient", unit="log amplitude")
    if frame.empty:
        target.reason = "Oylik o‘rtacha bozor narxlari (SIAT) oynada yo‘q"
        return target
    series = frame.groupby(["product_key", "obs_date"], as_index=False)["price_value"].mean()
    amplitudes, phases = [], []
    for _, part in series.groupby("product_key"):
        if len(part) < MIN_SEASONAL_MONTHS:
            continue
        t = np.array([_months(window.start, d) for d in part["obs_date"]], dtype=float)
        y = np.log(part["price_value"].to_numpy(float))
        month = np.array([d.month for d in part["obs_date"]], dtype=float)
        angle = 2 * math.pi * (month - 1) / 12.0
        x = np.column_stack([np.ones_like(t), t, t * t, np.sin(angle), np.cos(angle)])
        coef, *_ = np.linalg.lstsq(x, y, rcond=None)
        a, b = coef[3], coef[4]
        amplitudes.append(math.hypot(a, b))
        phases.append(math.atan2(a, b))  # peak where sin/cos combination is largest
    target.n = len(amplitudes)
    target.__dict__.update(_lineage(frame))
    if target.n < 3:
        target.reason = f"{target.n} toifada kamida {MIN_SEASONAL_MONTHS} oy bor (kamida 3 toifa kerak)"
        return target
    amp = np.array(amplitudes)
    rng = np.random.default_rng(seed)
    boot = [float(np.median(rng.choice(amp, size=len(amp), replace=True))) for _ in range(BOOTSTRAP)]
    peak_angle = math.atan2(float(np.mean(np.sin(phases))), float(np.mean(np.cos(phases))))
    peak_month = (peak_angle * 12 / (2 * math.pi)) % 12 + 1  # 1..13 (fractional)
    target.status = "ok"
    target.value = float(np.median(amp))
    target.se = float(np.std(boot, ddof=1))
    target.extra = {
        "peak_month": round(peak_month, 2),
        "peak_day_of_year": int(round((peak_month - 1) * 30.44)) + 1,
    }
    return target


def exchange_daily_moves(con: Any, window: Window) -> Target:
    frame = _prices(con, ("range_min", "range_max"), "day", window)
    target = Target("exchange_daily_moves", window, "insufficient", unit="share / percent")
    if frame.empty:
        target.reason = "Birjaning kunlik narx oralig‘i (uzex.uz) oynada yo‘q"
        return target
    lo = frame[frame["price_type"] == "range_min"].groupby(
        ["dataset_id", "entity_id", "product_key", "obs_date"]
    )
    hi = frame[frame["price_type"] == "range_max"].groupby(
        ["dataset_id", "entity_id", "product_key", "obs_date"]
    )
    mid = pd.concat(
        [lo["price_value"].min().rename("lo"), hi["price_value"].max().rename("hi")], axis=1
    ).dropna()
    mid = (
        mid.assign(mid=(mid["lo"] + mid["hi"]) / 2)
        .reset_index()
        .sort_values(["dataset_id", "entity_id", "product_key", "obs_date"])
    )
    # consecutive observed days of the dataset (its activity calendar); a skipped trading day breaks the pair
    days = {ds: sorted(set(part["obs_date"])) for ds, part in mid.groupby("dataset_id")}
    position = {(ds, d): i for ds, ds_days in days.items() for i, d in enumerate(ds_days)}
    g = mid.groupby(["dataset_id", "entity_id", "product_key"], sort=False)
    prev_date, prev_mid = g["obs_date"].shift(1), g["mid"].shift(1)
    consecutive = [
        isinstance(p, date) and position[(ds, d)] - position[(ds, p)] == 1
        for ds, d, p in zip(mid["dataset_id"], mid["obs_date"], prev_date, strict=True)
    ]
    changes = np.log(mid["mid"] / prev_mid)[consecutive].to_numpy(float)
    target.n = len(changes)
    target.__dict__.update(_lineage(frame))
    if target.n < MIN_DAILY_MOVES:
        target.reason = f"{target.n} ta ketma-ket kun jufti (kamida {MIN_DAILY_MOVES} kerak)"
        return target
    moved = np.abs(changes) > 1e-4
    freq = float(moved.mean())
    sizes = 100 * changes[moved]
    target.status = "ok"
    target.value = freq
    target.se = float(math.sqrt(max(freq * (1 - freq), 1e-12) / target.n))
    sd = float(np.std(sizes, ddof=1)) if len(sizes) > 1 else None
    target.extra = {
        "change_sd_pct": sd,
        "change_sd_se": sd / math.sqrt(2 * (len(sizes) - 1)) if sd is not None else None,
        "nonzero_changes": int(moved.sum()),
        "series": int(g.ngroups),
        "note_uz": "Birja kotirovkasining kunlik oralig‘i: ulgurji xarajat o‘zgarishining taxminiy ko‘rsatkichi",
    }
    return target


def usd_uzs_path(con: Any, window: Window) -> Target:
    frame = con.execute(
        f"""SELECT dataset_id, data_class, source_url AS source_id, CAST(obs_date AS DATE) AS obs_date, value
            FROM obs.factor_observations
            WHERE factor_id = 'usd_uzs' AND data_class IN ({_in(OBSERVED)}) AND obs_date BETWEEN ? AND ?
            ORDER BY obs_date""",
        [window.start, window.end],
    ).df()
    target = Target("usd_uzs_path", window, "insufficient", unit="log/day")
    if frame.empty:
        target.reason = "USD/UZS rasmiy kursi (CBU) oynada yo‘q"
        return target
    frame["obs_date"] = pd.to_datetime(frame["obs_date"]).dt.date
    frame = frame.groupby("obs_date", as_index=False).agg(
        value=("value", "mean"),
        dataset_id=("dataset_id", "first"),
        data_class=("data_class", "first"),
        source_id=("source_id", "first"),
    )
    gaps = np.array(
        [(b - a).days for a, b in zip(frame["obs_date"][:-1], frame["obs_date"][1:], strict=True)]
    )
    r = np.diff(np.log(frame["value"].to_numpy(float)))
    target.n = len(r)
    target.__dict__.update(_lineage(frame))
    if target.n < MIN_FX_RETURNS:
        target.reason = f"{target.n} ta kurs o‘zgarishi (kamida {MIN_FX_RETURNS} kerak)"
        return target
    drift = float(r.sum() / gaps.sum())
    per_day = r / np.sqrt(gaps)
    target.status = "ok"
    target.value = drift
    target.se = float(np.std(per_day, ddof=1) / math.sqrt(gaps.sum()))
    target.extra = {"vol_daily_pct": float(100 * np.std(per_day - drift * np.sqrt(gaps), ddof=1))}
    return target


def district_dispersion(con: Any, window: Window) -> Target:
    frame = _prices(con, ("district_average",), "week", window)
    target = Target("district_dispersion", window, "insufficient", unit="coefficient of variation")
    if frame.empty:
        target.reason = "Tuman o‘rtacha narxlari (narxtahlil) oynada yo‘q"
        return target
    per = frame.groupby(["product_key", "obs_date", "entity_id"])["price_value"].mean().reset_index()
    cvs = []
    for _, part in per.groupby(["product_key", "obs_date"]):
        if len(part) >= 3:
            v = part["price_value"].to_numpy(float)
            cvs.append(float(np.std(v, ddof=1) / np.mean(v)))
    target.n = len(cvs)
    target.__dict__.update(_lineage(frame))
    target.extra = {
        "districts": int(per["entity_id"].nunique()),
        "categories": int(per["product_key"].nunique()),
    }
    if target.n < MIN_DISPERSION_POINTS:
        target.reason = (
            f"{target.n} ta toifa-sana (kamida {MIN_DISPERSION_POINTS} kerak, har birida 3+ tuman)"
        )
        return target
    target.status = "ok"
    target.value = float(np.median(cvs))
    target.se = float(1.2533 * np.std(cvs, ddof=1) / math.sqrt(target.n)) if target.n > 1 else None
    return target


def price_level(con: Any, observed_product_key: str, window: Window) -> Target:
    """The latest observed monthly average market price of one product in the window (an initial condition for the
    run's price level, not a fitted moment: it is not validated)."""
    frame = _prices(con, ("average_market",), "month", window)
    frame = frame[frame["product_key"] == observed_product_key]
    target = Target(
        f"price_level:{observed_product_key}", window, "insufficient", unit="so‘m per published unit"
    )
    if frame.empty:
        target.reason = f"{observed_product_key}: oylik o‘rtacha bozor narxi oynada yo‘q"
        return target
    monthly = frame.groupby("obs_date")["price_value"].mean().sort_index()
    target.__dict__.update(_lineage(frame))
    target.status = "ok"
    target.n = len(monthly)
    target.value = float(monthly.iloc[-1])
    last = monthly.iloc[-3:]
    target.extra = {
        "as_of": monthly.index[-1].isoformat(),
        "last_months": {d.isoformat(): float(v) for d, v in last.items()},
        "unit": str(
            con.execute(
                "SELECT any_value(unit) FROM obs.price_observations WHERE product_key = ? AND price_type = 'average_market'",
                [observed_product_key],
            ).fetchone()[0]
        ),
    }
    return target


TARGETS = {
    "monthly_price_growth": monthly_growth,
    "seasonal_amplitude": seasonality,
    "exchange_daily_moves": exchange_daily_moves,
    "usd_uzs_path": usd_uzs_path,
    "district_dispersion": district_dispersion,
}


def all_targets(con: Any, window: Window, overrides: Mapping[str, Window] | None = None) -> list[Target]:
    """Every target in the window (or in its own window when the sources cover different periods)."""
    return [fn(con, (overrides or {}).get(name, window)) for name, fn in TARGETS.items()]
