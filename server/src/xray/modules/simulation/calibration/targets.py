"""Observed calibration targets, read from a snapshot's obs.* layer.

Only observed data classes are used (observed_public, observed_authorized, aggregated_observations); the organizer's
synthetic registry and simulation outputs are never a target. Every target carries its dataset ids, data class,
source references, window and sample size, and a standard error so the validation step can tell agreement from noise.

  monthly_price_growth     SIAT average market prices (price_type average_market, freq month): mean month-on-month
                           log growth across categories (equal weights: food categories of Tashkent markets, a proxy
                           for the general price level, not the CPI), per month then over months; standard error
                           clustered by calendar year (seasonality is not noise of the trend) -> inflation_annual_pct
  seasonal_amplitude       the same series: per category with >= 24 months, detrended log price regressed on the annual
                           sine and cosine; median amplitude and circular-mean peak across categories (bootstrap over
                           categories) -> seasonal_amplitude_pct, seasonal_peak_day_of_year
  exchange_daily_moves     uzex.uz published daily range (range_min/range_max, freq day), per bound (never averaged):
                           a pair of consecutive trading days (dataset calendar) is a change when either bound moved;
                           identical series counted once; day-clustered standard error; the standard deviation of the
                           bound changes -> wholesale_change_prob_daily, wholesale_change_sd_pct
  usd_uzs_path             CBU rates (obs.factor_observations usd_uzs): log changes per elapsed day -> fx_drift_annual_pct,
                           fx_vol_daily_pct (needs MIN_FX_RETURNS changes)
  district_dispersion      narx.stat.uz district averages (price_type district_average) of ONE region: cross-district
                           coefficient of variation per category and date with >= 3 districts; the median -> the check
                           of the calibrated model (msm.py), not a fit
  district_level           the same rows: the between-district sd of the price level a district shares across
                           categories (log), net of the category-specific and week-to-week parts (method of moments,
                           95 % interval chi-square(D - 1)) -> location_dispersion_sd

A target with too few observations is returned with status "insufficient" and the reason; its parameter stays a
scenario assumption. Daily seller-level price-change frequency is never calibrated from these aggregates."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

OBSERVED = ("observed_public", "observed_authorized", "aggregated_observations")
MIN_GROWTH_MONTHS = 12
MIN_GROWTH_YEARS = 3
MIN_SEASONAL_MONTHS = 24
MIN_DAILY_MOVES = 30
MIN_FX_RETURNS = 60
MIN_DISPERSION_POINTS = 2
MIN_LEVEL_DISTRICTS = 4
MIN_LEVEL_CATEGORIES = 3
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
        f"""SELECT dataset_id, data_class, source_id, entity_id, region_id, product_key,
                   CAST(obs_date AS DATE) AS obs_date, price_type, price_value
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
    years = np.array([d.year for d in per_month.index])
    if len(set(years.tolist())) < MIN_GROWTH_YEARS:
        target.reason = (
            f"{len(set(years.tolist()))} yil (kamida {MIN_GROWTH_YEARS} kerak: xato yillar bo‘yicha)"
        )
        return target
    # clustered by calendar year: the within-year seasonal swing of food prices is not sampling noise of the trend
    se = _cluster_se(per_month.to_numpy(float), years)
    if not math.isfinite(se):
        target.reason = "Xato yillar bo‘yicha hisoblanmadi"
        return target
    target.status = "ok"
    target.value = float(per_month.mean())
    target.se = se
    target.extra |= {
        "years": len(set(years.tolist())),
        "note_uz": "SIAT Toshkent bozorlari oziq-ovqat toifalari, teng vaznli o‘sish: umumiy narx darajasi (IIN) "
        "emas, uning proksisi",
    }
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


def trading_days(con: Any, dataset_id: str, observed: set[date]) -> tuple[list[date], str]:
    """The dataset's trading calendar (meta.datasets.calendar_id); without one, Mon-Fri plus observed days."""
    row = con.execute("SELECT calendar_id FROM meta.datasets WHERE dataset_id = ?", [dataset_id]).fetchone()
    if row and row[0]:
        days = [
            pd.Timestamp(d).date()
            for (d,) in con.execute(
                "SELECT cal_date FROM obs.trading_calendar WHERE calendar_id = ? AND is_trading_day ORDER BY 1",
                [row[0]],
            ).fetchall()
        ]
        if days:
            return sorted(set(days) | observed), f"calendar:{row[0]}"
    first, last = min(observed), max(observed)
    span = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    return sorted(
        {d for d in span if d.weekday() < 5} | observed
    ), "weekday_rule (derived: no calendar stored)"


def _cluster_se(x: np.ndarray, clusters: np.ndarray) -> float:
    """Standard error of the mean of x with observations clustered (here: by day)."""
    n = len(x)
    mean = float(x.mean())
    sums = pd.Series(x - mean).groupby(clusters).sum().to_numpy(float)
    c = len(sums)
    if c < 2:
        return float("nan")
    return float(math.sqrt((sums**2).sum() * c / (c - 1)) / n)


def exchange_daily_moves(con: Any, window: Window) -> Target:
    """Daily moves of the published exchange range, per bound (the pair is never averaged).

    A series is dataset x entity x product with its two bounds. For two consecutive trading days of the dataset's
    calendar where the series is observed on both, the pair counts as a change when either bound moved (|log change|
    > 1e-4); the sizes are the log changes of the bounds that moved. Series publishing identical bounds on both days
    of a pair are counted once. The share's standard error is clustered by day (series move together)."""
    frame = _prices(con, ("range_min", "range_max"), "day", window)
    target = Target("exchange_daily_moves", window, "insufficient", unit="share / percent")
    if frame.empty:
        target.reason = "Birjaning kunlik narx oralig‘i (uzex.uz) oynada yo‘q"
        return target
    keys = ["dataset_id", "entity_id", "product_key", "obs_date"]
    lo = frame[frame["price_type"] == "range_min"].groupby(keys)["price_value"].min().rename("lo")
    hi = frame[frame["price_type"] == "range_max"].groupby(keys)["price_value"].max().rename("hi")
    bounds = pd.concat([lo, hi], axis=1).dropna().reset_index()
    pairs: list[tuple[str, str, date, float, float, float, float]] = []
    gaps = 0
    bases: set[str] = set()
    for ds, part in bounds.groupby("dataset_id"):
        days, basis = trading_days(con, str(ds), set(part["obs_date"]))
        bases.add(basis)
        position = {d: i for i, d in enumerate(days)}
        for (_, product), raw in part.groupby(["entity_id", "product_key"]):
            series = raw.sort_values("obs_date")
            rows = list(zip(series["obs_date"], series["lo"], series["hi"], strict=True))
            for (d0, lo0, hi0), (d1, lo1, hi1) in zip(rows[:-1], rows[1:], strict=True):
                if position[d1] - position[d0] != 1:
                    gaps += 1  # a missing trading day in between: no one-day change is computed across it
                    continue
                pairs.append((str(ds), str(product), d1, float(lo0), float(hi0), float(lo1), float(hi1)))
    target.__dict__.update(_lineage(frame))
    unique = sorted(set(pairs))  # identical series (same product, day and bounds on both days) count once
    duplicates = len(pairs) - len(unique)
    target.n = len(unique)
    target.extra = {
        "calendar": sorted(bases),
        "pairs_across_gaps_skipped": gaps,
        "identical_series_pairs_dropped": duplicates,
        "series": int(bounds.groupby(["dataset_id", "entity_id", "product_key"]).ngroups),
        "note_uz": "Birja kotirovkasining kunlik oralig‘i, chegaralar alohida: ulgurji xarajat o‘zgarishining "
        "taxminiy ko‘rsatkichi",
    }
    if target.n < MIN_DAILY_MOVES:
        target.reason = f"{target.n} ta ketma-ket savdo kuni jufti (kamida {MIN_DAILY_MOVES} kerak)"
        return target
    arr = np.array([u[3:] for u in unique], dtype=float)
    d_lo, d_hi = np.log(arr[:, 2] / arr[:, 0]), np.log(arr[:, 3] / arr[:, 1])
    moved_lo, moved_hi = np.abs(d_lo) > 1e-4, np.abs(d_hi) > 1e-4
    moved = (moved_lo | moved_hi).astype(float)
    days_of = np.array([u[2].toordinal() for u in unique])
    sizes = 100 * np.concatenate([d_lo[moved_lo], d_hi[moved_hi]])
    size_days = np.concatenate([days_of[moved_lo], days_of[moved_hi]])
    se = _cluster_se(moved, days_of)
    if not math.isfinite(se):
        target.reason = "Juftliklar bitta kunda: kunlar bo‘yicha xato hisoblanmaydi"
        return target
    target.status = "ok"
    target.value = float(moved.mean())
    target.se = se
    sd = float(np.std(sizes, ddof=1)) if len(sizes) > 1 else None
    change_days = len(set(size_days.tolist()))
    target.extra |= {
        "change_sd_pct": sd,
        "change_sd_se": sd / math.sqrt(2 * (change_days - 1)) if sd is not None and change_days > 1 else None,
        "changed_pairs": int(moved.sum()),
        "bound_changes": len(sizes),
        "change_days": change_days,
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


def _district_frame(con: Any, window: Window, region_id: str | None, target: Target) -> pd.DataFrame | None:
    """One region's district averages in the window: a stated region, or else the region with the most districts in
    the window (ties by id). Districts of different regions are never pooled: a nationwide figure would measure
    regional price levels, not local dispersion. None, with the reason on the target, when there are none."""
    frame = _prices(con, ("district_average",), "week", window)
    if frame.empty:
        target.reason = "Tuman o‘rtacha narxlari oynada yo‘q"
        return None
    frame["region_id"] = frame["region_id"].fillna("")
    counts = frame.groupby("region_id")["entity_id"].nunique()
    if region_id is None:
        chosen = str(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0])
    else:
        chosen = region_id
    target.extra = {
        "region_id": chosen or None,
        "region_stated": region_id is not None,
        "regions_available": int(len(counts)),
        "districts_total": int(frame["entity_id"].nunique()),
    }
    frame = frame[frame["region_id"] == chosen]
    if frame.empty:
        target.extra["districts"] = 0
        target.reason = f"{region_id}: hududda tuman narxlari oynada yo‘q"
        return None
    return frame


def district_dispersion(con: Any, window: Window, region_id: str | None = None) -> Target:
    """Median over category-weeks of the coefficient of variation across the districts of ONE region
    (_district_frame)."""
    target = Target("district_dispersion", window, "insufficient", unit="coefficient of variation")
    frame = _district_frame(con, window, region_id, target)
    if frame is None:
        return target
    per = frame.groupby(["product_key", "obs_date", "entity_id"])["price_value"].mean().reset_index()
    cvs = []
    for _, part in per.groupby(["product_key", "obs_date"]):
        if len(part) >= 3:
            v = part["price_value"].to_numpy(float)
            cvs.append(float(np.std(v, ddof=1) / np.mean(v)))
    target.n = len(cvs)
    target.__dict__.update(_lineage(frame))
    target.extra.update(
        districts=int(per["entity_id"].nunique()),
        categories=int(per["product_key"].nunique()),
    )
    if target.n < MIN_DISPERSION_POINTS:
        target.reason = (
            f"{target.n} ta toifa-sana (kamida {MIN_DISPERSION_POINTS} kerak, har birida 3+ tuman)"
        )
        return target
    target.status = "ok"
    target.value = float(np.median(cvs))
    target.se = float(1.2533 * np.std(cvs, ddof=1) / math.sqrt(target.n)) if target.n > 1 else None
    return target


def level_components(frame: pd.DataFrame) -> dict[str, Any]:
    """Variance components of one region's log district averages (method of moments):

        log p[c, w, d] = a[c, w] + L[d] + v[c, d] + u[c, w, d]

    L is the price level a district shares across categories (its sd, `sigma`, is the moment for
    location_dispersion_sd), v a persistent category-specific district deviation, u week-to-week noise. A district's
    mean deviation from the category-week means, b[d], has variance sigma^2 + (sd_v^2 + sd_u^2 / W) / C[d]; that second
    term is estimated from the cells' doubly centred residuals around b[d] ((C - 1)(D - 1) degrees of freedom when
    balanced) and removed. The 95 % interval treats the variance of b[d] as chi-square with D - 1 degrees of freedom
    and the removed term as known. Districts seen in fewer than half as many categories as the best-covered one are
    left out (their mean is mostly category noise); a category-week needs >= 3 districts."""
    g = frame.groupby(["product_key", "obs_date", "entity_id"], as_index=False)["price_value"].mean()
    g["y"] = np.log(g["price_value"].to_numpy(float))
    cats = g.groupby("entity_id")["product_key"].nunique()
    keep = cats[cats >= cats.max() / 2].index
    out: dict[str, Any] = {"districts_left_out": int(len(cats) - len(keep))}
    g = g[g["entity_id"].isin(keep)]
    g = g[g.groupby(["product_key", "obs_date"])["y"].transform("size") >= 3].copy()
    out.update(
        districts=int(g["entity_id"].nunique()),
        categories=int(g["product_key"].nunique()),
        weeks=int(g["obs_date"].nunique()),
    )
    if out["districts"] < MIN_LEVEL_DISTRICTS or out["categories"] < MIN_LEVEL_CATEGORIES:
        return out
    g["dev"] = g["y"] - g.groupby(["product_key", "obs_date"])["y"].transform("mean")
    cells = g.groupby(["product_key", "entity_id"], as_index=False).agg(
        cell=("dev", "mean"), weeks=("dev", "size")
    )
    g = g.merge(cells, on=["product_key", "entity_id"])
    b = cells.groupby("entity_id")["cell"].mean()
    d, c = len(b), int(out["categories"])
    n_cw = int(g.groupby(["product_key", "obs_date"]).ngroups)
    s2_r = float(((cells["cell"] - cells["entity_id"].map(b)) ** 2).sum()) / max(1, len(cells) - d - c + 1)
    s2_u = float(((g["dev"] - g["cell"]) ** 2).sum()) / max(1, len(g) - len(cells) - n_cw + c)
    s2_b = float(b.var(ddof=1))
    removed = float((1.0 / cells.groupby("entity_id").size()).mean()) * s2_r
    chi_hi, chi_lo = float(stats.chi2.ppf(0.975, d - 1)), float(stats.chi2.ppf(0.025, d - 1))
    out.update(
        sigma=math.sqrt(max(0.0, s2_b - removed)),
        interval=[
            math.sqrt(max(0.0, s2_b * (d - 1) / chi_hi - removed)),
            math.sqrt(max(0.0, s2_b * (d - 1) / chi_lo - removed)),
        ],
        raw_level_sd=math.sqrt(s2_b),
        removed_sd=math.sqrt(removed),
        category_district_sd=math.sqrt(max(0.0, s2_r - s2_u * float((1.0 / cells["weeks"]).mean()))),
        week_sd=math.sqrt(s2_u),
    )
    return out


def district_level(con: Any, window: Window, region_id: str | None = None) -> Target:
    """The between-district standard deviation of the price level a district shares across categories (log), in ONE
    region (_district_frame, level_components) -> location_dispersion_sd. The standard error is the 95 % interval's
    width / 3.92 (the interval is asymmetric; the error only feeds the validation-window comparison)."""
    target = Target("district_level", window, "insufficient", unit="log sd")
    frame = _district_frame(con, window, region_id, target)
    if frame is None:
        return target
    target.__dict__.update(_lineage(frame))
    parts = level_components(frame)
    target.n = int(parts["districts"])
    target.extra.update({k: v for k, v in parts.items() if k != "sigma"})
    if "sigma" not in parts:
        target.reason = (
            f"{parts['districts']} ta tuman, {parts['categories']} ta toifa: kamida {MIN_LEVEL_DISTRICTS} ta tuman va "
            f"{MIN_LEVEL_CATEGORIES} ta toifa kerak (tuman eng ko‘p kuzatilgan tumandagi toifalarning kamida yarmida "
            "kuzatilgan bo‘lishi kerak)"
        )
        return target
    lo, hi = parts["interval"]
    target.status = "ok"
    target.value = float(parts["sigma"])
    target.se = (hi - lo) / (2 * 1.96)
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
    "district_level": district_level,
}
DISTRICT_TARGETS = ("district_dispersion", "district_level")  # the same rows: one window key, one region


def all_targets(
    con: Any,
    window: Window,
    overrides: Mapping[str, Window] | None = None,
    *,
    dispersion_region_id: str | None = None,
) -> list[Target]:
    """Every target in the window (or in its own window when the sources cover different periods)."""
    out = []
    for name, fn in TARGETS.items():
        w = (overrides or {}).get("district_dispersion" if name in DISTRICT_TARGETS else name, window)
        if name == "district_dispersion":
            out.append(district_dispersion(con, w, dispersion_region_id))
        elif name == "district_level":
            out.append(district_level(con, w, dispersion_region_id))
        else:
            out.append(fn(con, w))
    return out
