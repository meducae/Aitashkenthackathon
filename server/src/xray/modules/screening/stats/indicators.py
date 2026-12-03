"""Rolling indicators of an observed price series for the chart (/grafik, directive 11): moving average, rolling median
and rolling volatility over a window of grid periods.

* The series is the one the chart draws: one dataset, product key and price type; one unit, or the market series (the
  period median over every unit's eligible rows, as obs_series defines it). Price types are never mixed.
* A window counts grid periods, not observations. A window that holds an unobserved period gives no value: nothing is
  filled or interpolated, so an indicator never claims a period the source does not have.
* Moving average and rolling median are of the period prices in the window. Rolling volatility is the sample standard
  deviation of the window's log changes between consecutive periods, in percent per period (it needs the window's
  periods and the one before them observed). It describes the series' own variability, never a finding.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from xray.contracts.analytics import AnalyticsContext
from xray.contracts.results import AnalyticResult, QualityReport
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.errors import UnprocessableData
from xray.core.schemas import Eligibility
from xray.modules.screening.stats.common import column, fact, now_utc, source_ref, table
from xray.modules.screening.stats.methods import ROLLING_INDICATORS
from xray.modules.screening.stats.obs_series import (
    FREQ_LABEL_UZ,
    FREQ_RANK,
    SeriesKey,
    choose_freq,
    load_entity_series,
    load_market_series,
    output_context,
    position_dates,
    price_types,
    require_dataset,
)

KIND = "rolling_indicators"


@dataclass(frozen=True)
class IndicatorQuery:
    dataset_id: str
    product_key: str
    price_type: str | None = None  # required when the product has several price types
    entity_id: str | None = None  # None: the market series of the dataset
    freq: str | None = None  # None: the finest frequency the series supports (never finer than its source)
    window: int = 4  # grid periods per window
    date_from: date | None = None
    date_to: date | None = None


def rolling(
    values: Sequence[float | None], window: int
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """Moving average, rolling median and rolling volatility (% per period) for each position of a gap-aware series:
    None where the window holds an unobserved period (volatility also needs the period before the window)."""
    mean: list[float | None] = []
    median: list[float | None] = []
    vol: list[float | None] = []
    for i in range(len(values)):
        span = [v for v in values[max(i - window + 1, 0) : i + 1] if v is not None]
        full = i >= window - 1 and len(span) == window
        mean.append(statistics.fmean(span) if full else None)
        median.append(float(statistics.median(span)) if full else None)
        prior = [v for v in values[max(i - window, 0) : i + 1] if v is not None and v > 0]
        if i >= window and len(prior) == window + 1:
            changes = [math.log(prior[j] / prior[j - 1]) for j in range(1, len(prior))]
            vol.append(100 * statistics.stdev(changes))
        else:
            vol.append(None)
    return mean, median, vol


def _price_type(con: object, q: IndicatorQuery) -> str:
    types = price_types(con, q.dataset_id, q.product_key)  # type: ignore[arg-type]
    if not types:
        raise UnprocessableData(
            f"«{q.product_key}» mahsuloti «{q.dataset_id}» to‘plamida yo‘q.",
            code="unknown_product_key",
            extra={"product_key": q.product_key},
        )
    if q.price_type is None:
        if len(types) > 1:
            raise UnprocessableData(
                "Bir nechta narx turi bor: price_type ni tanlang (turlar aralashtirilmaydi).",
                code="price_type_required",
                extra={"known": ", ".join(types)},
            )
        return types[0]
    if q.price_type not in types:
        raise UnprocessableData(
            f"«{q.price_type}» narx turi bu mahsulot uchun yo‘q.",
            code="unknown_price_type",
            extra={"known": ", ".join(types)},
        )
    return q.price_type


def rolling_indicators(ctx: AnalyticsContext, q: IndicatorQuery) -> AnalyticResult:
    con = ctx.duck()
    info = require_dataset(con, q.dataset_id)
    price_type = _price_type(con, q)
    key = SeriesKey(q.dataset_id, q.product_key, price_type)
    ids = [q.entity_id] if q.entity_id else None
    choice = choose_freq(con, info, key, ids, q.date_from, q.date_to)
    if choice is None:
        raise UnprocessableData("Tanlangan doirada kuzatuv yo‘q.", code="no_observations")
    freq = q.freq or choice.freq
    if freq not in FREQ_RANK:
        raise UnprocessableData(f"Noma’lum chastota: {freq}.", code="unknown_freq")
    if FREQ_RANK[freq] < FREQ_RANK[choice.source_freq]:
        raise UnprocessableData(
            f"Qator manbada {FREQ_LABEL_UZ[choice.source_freq]}: undan maydaroq chastota hosil qilinmaydi.",
            code="freq_finer_than_source",
        )
    series = (
        load_entity_series(con, info, key, freq, ids, q.date_from, q.date_to).get(str(q.entity_id))
        if q.entity_id
        else load_market_series(con, info, key, freq, q.date_from, q.date_to)
    )
    rows: list[list[object]] = []
    days: list[date] = []
    observed = 0
    if series is not None and len(series):
        first, last = int(series.index.min()), int(series.index.max())
        level = dict(zip(series.index.tolist(), series.price.tolist(), strict=True))
        counts = dict(zip(series.index.tolist(), series.n_obs.tolist(), strict=True))
        positions = list(range(first, last + 1))
        values = [level.get(p) for p in positions]
        mean, median, vol = rolling(values, q.window)
        for pos, day, value, m, md, v in zip(
            positions, position_dates(series.grid, positions), values, mean, median, vol, strict=True
        ):
            observed += value is not None
            days.append(day)
            rows.append([
                day.isoformat(),
                None if value is None else round(value, 6),
                int(counts.get(pos, 0)),
                None if m is None else round(m, 6),
                None if md is None else round(md, 6),
                None if v is None else round(v, 6),
            ])  # fmt: skip
    context = output_context(con, info, ctx.snapshot_id, [info.provenance])
    cols = [
        column("period", Type.date, Role.dimension, "Davr"),
        column("value", Type.number, Role.measure, "Narx (davr medianasi)"),
        column("observations", Type.integer, Role.measure, "Kuzatuvlar"),
        column("moving_average", Type.number, Role.measure, f"Sirg‘aluvchi o‘rtacha ({q.window} davr)"),
        column("rolling_median", Type.number, Role.measure, f"Sirg‘aluvchi mediana ({q.window} davr)"),
        column("volatility_pct", Type.number, Role.measure, f"Volatillik ({q.window} davr), %", unit="%"),
    ]
    params = {
        "dataset_id": q.dataset_id,
        "product_key": q.product_key,
        "price_type": price_type,
        "entity_id": q.entity_id,
        "freq": freq,
        "window": q.window,
        "date_from": q.date_from.isoformat() if q.date_from else None,
        "date_to": q.date_to.isoformat() if q.date_to else None,
    }
    gaps = len(rows) - observed
    limitations = [
        "Oyna ichida kuzatilmagan davr bo‘lsa, ko‘rsatkich berilmaydi: hech narsa to‘ldirilmaydi.",
        "Volatillik — oynadagi ketma-ket davrlar log o‘zgarishlarining standart chetlanishi (har davr uchun, %): "
        "qatorning o‘z o‘zgaruvchanligi, xulosa emas.",
    ]
    if gaps:
        limitations.append(f"{gaps} ta grid davri kuzatilmagan: ular bo‘sh qoladi.")
    return AnalyticResult(
        kind=KIND,
        title_uz="Sirg‘aluvchi ko‘rsatkichlar",
        context=context,
        params=params,
        eligibility=Eligibility(
            eligible=observed > 0,
            reasons=[] if observed else ["Tanlangan doirada kuzatuv yo‘q."],
            requirements={"window": f"{q.window} ta ketma-ket kuzatilgan davr"},
        ),
        tables=[table("indicators", "Sirg‘aluvchi ko‘rsatkichlar", cols, rows)],
        facts=[
            fact("freq", "Chastota", FREQ_LABEL_UZ[freq]),
            fact("window", "Oyna", q.window, "davr"),
            fact("periods", "Grid davrlari", len(rows), "ta"),
            fact("observed_periods", "Kuzatilgan davrlar", observed, "ta"),
        ],
        quality=QualityReport(
            eligible_observations=int(sum(int(r[2]) for r in rows)),  # type: ignore[call-overload]
            coverage={"periods": len(rows), "observed_periods": observed},
            limitations=limitations,
        ),
        method=ROLLING_INDICATORS.info({"window": q.window, "freq": freq}),
        source_refs=[
            source_ref(
                context,
                filters=params,
                observation_ids=[],
                observation_count=int(sum(int(r[2]) for r in rows)),  # type: ignore[call-overload]
                period_start=days[0] if days else None,
                period_end=days[-1] if days else None,
                method_id=ROLLING_INDICATORS.method_id,
                method_version=ROLLING_INDICATORS.version,
                table_name="obs.price_observations",
            )
        ],
        computed_at=now_utc(),
    )
