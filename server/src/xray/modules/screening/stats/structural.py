"""detect_structural_changes: change points in the level and trend of a price series (PELT or CUSUM via ruptures).

Pipeline per series (market, or each requested seller): log of the period median price -> Hampel identifier for
isolated spikes -> PELT with a piecewise-linear cost and a BIC penalty, or Page's CUSUM on standardized returns with
least-squares dating -> drop breaks whose sustained shift is economically immaterial -> segment description."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from xray.contracts.analytics import AnalyticsContext, StructuralChangeRequest
from xray.contracts.results import AnalyticResult, QualityReport
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.schemas import Eligibility
from xray.modules.screening.stats import robust
from xray.modules.screening.stats.common import (
    FREQ_LABEL,
    MEASURE_LABEL,
    RELIABILITY_LABEL,
    column,
    data_context,
    exchange_limitations,
    fact,
    now_utc,
    num,
    pct,
    product_info,
    scope_filters,
    single_product,
    source_ref,
    table,
    thin_period_warning,
)
from xray.modules.screening.stats.methods import CUSUM, PELT
from xray.modules.screening.stats.series import PeriodSeries, load_series

KIND = "screening.structural_changes"
TITLE = "Narx darajasi va trendidagi tuzilmaviy o‘zgarishlar"


@dataclass
class SeriesAnalysis:
    series: PeriodSeries
    sigma: float
    penalty: float | None
    cleaned: np.ndarray
    replaced: np.ndarray
    local: np.ndarray
    change_points: list[int]
    immaterial: list[int]
    fits: list[robust.SegmentFit]
    alarms: dict[int, robust.CusumAlarm] = field(default_factory=dict)


def _name(series: PeriodSeries) -> str:
    return f"sotuvchi {series.seller_inn}" if series.seller_inn else "bozor qatori"


def analyse_series(series: PeriodSeries, method: str, min_segment: int) -> SeriesAnalysis | str:
    """The full pipeline for one series, or the reason it cannot run."""
    n = len(series)
    if n < 2 * min_segment:
        return f"{_name(series)}: {n} davr bor; ikki segment uchun kamida 2·min_segment = {2 * min_segment} davr kerak."
    level = series.log_price
    index = series.index
    sigma = robust.noise_sigma(level, index)
    cleaned, replaced, local = robust.hampel(level, robust.hampel_width(min_segment), sigma)
    alarms: dict[int, robust.CusumAlarm] = {}
    penalty: float | None = None
    if method == "pelt":
        penalty = robust.bic_penalty(sigma, n)
        raw = robust.pelt_linear(cleaned, index, min_segment, penalty)
    else:
        returns = np.full(n, np.nan)
        returns[1:] = np.where(np.diff(index) <= 1, np.diff(cleaned), np.nan)
        valid = returns[np.isfinite(returns)]
        if valid.size < 2 * min_segment:
            return (
                f"{_name(series)}: {valid.size} ta ketma-ket o‘zgarish bor; CUSUM uchun kamida "
                f"{2 * min_segment} ta kerak."
            )
        scale = max(robust.robust_scale(valid), robust.SIGMA_FLOOR * math.sqrt(2.0))
        z = (returns - float(np.median(valid))) / scale
        accepted: list[robust.CusumAlarm] = []
        last = 0
        for alarm in sorted(robust.page_cusum(z), key=lambda a: a.position):
            if alarm.position - last >= min_segment and n - alarm.position >= min_segment:
                accepted.append(alarm)
                last = alarm.position
        ranges = [(a.position, max(a.position, min(a.alarm_position, n - min_segment))) for a in accepted]
        refined = robust.refine_positions(cleaned, index, ranges, min_segment)
        alarms = dict(zip(refined, accepted, strict=True))
        raw = robust.enforce_min_segment(refined, n, min_segment)
    kept, immaterial = robust.prune_immaterial(cleaned, index, raw, min_segment)
    fits = robust.fit_segments(cleaned, index, kept)
    return SeriesAnalysis(series, sigma, penalty, cleaned, replaced, local, kept, immaterial, fits, alarms)


def detect_structural_changes(ctx: AnalyticsContext, req: StructuralChangeRequest) -> AnalyticResult:
    product_key = single_product(req)
    context = data_context(ctx, req.dataset_id)
    spec = PELT if req.method == "pelt" else CUSUM
    parameters: dict[str, Any] = {
        "method": req.method,
        "min_segment": req.min_segment,
        "freq": req.freq.value,
        "measure": req.measure.value,
        "reliability": req.reliability.value,
        "series": "sotuvchi bo‘yicha alohida" if req.seller_inn else "bozor (barcha sotuvchilar)",
        "transform": "log narx darajasi; segment ichida chiziq y = a + b·t (t — kalendar davr tartib raqami)",
        "sigma": "1,4826·MAD(Δ log narx)/√2, quyi chegara 0,001",
        "hampel": {
            "half_width": robust.hampel_width(req.min_segment),
            "threshold": f"max({robust.HAMPEL_THRESHOLD}·σ̂; {robust.MATERIAL_SHIFT})",
        },
        "material_shift_log": robust.MATERIAL_SHIFT,
        "reproducibility": "deterministik: tasodifiylik yo‘q, bir xil snapshot va parametrlar bir xil natija beradi",
    }
    if req.method == "pelt":
        parameters.update(search="ruptures.Pelt, jump = 1 (aniq)", penalty="β = 3·σ̂²·ln n (BIC)")
    else:
        parameters.update(
            k=robust.CUSUM_K, h=robust.CUSUM_H, dating="yugurish boshi, so‘ng eng kichik kvadratlar"
        )
    limitations = [
        *exchange_limitations(context),
        f"Qator: {MEASURE_LABEL[req.measure]}ning har {FREQ_LABEL[req.freq]}lik medianasi; "
        f"{RELIABILITY_LABEL[req.reliability]}.",
        "Uzilish narx yo‘lining o‘zgarganini ko‘rsatadi, sababini emas: umumiy bozor zarbasi, xomashyo narxi yoki "
        "sotuvchilar tarkibining o‘zgarishi ham shunday ko‘rinadi.",
        "Shovqin avtokorrelyatsiyaga ega bo‘lsa (masalan, sotuvchilar tarkibi haftadan-haftaga o‘zgarsa), BIC "
        "jarimasi qo‘shimcha uzilishlarga yo‘l qo‘yishi mumkin.",
    ]
    if req.seller_inn:
        limitations.append(
            "Sotuvchi STIR bo‘yicha yuridik shaxs; egalik aloqalari va mustaqilligi tekshirilmagan."
        )
    info = product_info(ctx, req.dataset_id, product_key)
    price_unit = info.price_unit_label if info else "so‘m/birlik"

    def result(
        eligible: bool,
        reasons: list[str],
        tables: list[Any],
        facts: list[Any],
        quality: QualityReport,
        refs: list[Any],
    ) -> AnalyticResult:
        return AnalyticResult(
            kind=KIND,
            title_uz=TITLE + (f": {info.label_uz}" if info else ""),
            context=context,
            params=req.model_dump(mode="json"),
            eligibility=Eligibility(
                eligible=eligible, reasons=reasons, requirements=dict(spec.prerequisites)
            ),
            tables=tables,
            facts=facts,
            quality=quality,
            method=spec.info(parameters),
            source_refs=refs,
            computed_at=now_utc(),
        )

    if info is None:
        reason = f"«{product_key}» mahsulot kaliti «{req.dataset_id}» ma’lumotlar to‘plamida yo‘q."
        return result(False, [reason], [], [], QualityReport(limitations=limitations), [])

    series_list, dropped = load_series(
        ctx, req, product_key, req.freq, req.measure, req.seller_inn, per_seller=bool(req.seller_inn)
    )
    reasons: list[str] = []
    analyses: list[SeriesAnalysis] = []
    for series in series_list:
        outcome = analyse_series(series, req.method, req.min_segment)
        if isinstance(outcome, str):
            reasons.append(outcome)
        else:
            analyses.append(outcome)
    if not series_list:
        reasons.append("Tanlangan doirada narxi musbat bitim yo‘q.")

    seller = column("seller_inn", Type.string, Role.identifier, "Sotuvchi STIR (bozor qatori uchun bo‘sh)")
    price_col = column("price", Type.number, Role.measure, "Davr medianasi narxi", price_unit, "UZS")
    segment_cols = [
        column("segment", Type.integer, Role.dimension, "Segment"),
        seller,
        column("start", Type.date, Role.dimension, "Boshlanish davri"),
        column("end", Type.date, Role.dimension, "Oxirgi davr"),
        column("periods", Type.integer, Role.measure, "Kuzatilgan davrlar", FREQ_LABEL[req.freq]),
        column("median_price", Type.number, Role.measure, "Segment medianasi narxi", price_unit, "UZS"),
        column(
            "level_start", Type.number, Role.measure, "Chiziq bo‘yicha boshlang‘ich daraja", price_unit, "UZS"
        ),
        column("level_end", Type.number, Role.measure, "Chiziq bo‘yicha oxirgi daraja", price_unit, "UZS"),
        column("slope_pct", Type.number, Role.measure, f"Trend, har {FREQ_LABEL[req.freq]}da", "%"),
        column(
            "median_change_pct",
            Type.number,
            Role.measure,
            "Oldingi segment medianasiga nisbatan o‘zgarish",
            "%",
        ),
        column(
            "jump_pct",
            Type.number,
            Role.measure,
            "Uzilishdagi sakrash",
            "%",
            None,
            "Yangi segment chizig‘i minus oldingi segment chizig‘ining davomi, uzilish davrida.",
        ),
    ]
    change_cols = [
        column("period", Type.date, Role.dimension, "Yangi segment boshlangan davr"),
        seller,
        column("direction", Type.string, Role.annotation, "Yo‘nalish (up — o‘sish, down — pasayish)"),
        column("jump_pct", Type.number, Role.measure, "Uzilishdagi sakrash", "%"),
        column(
            "divergence_pct",
            Type.number,
            Role.measure,
            "min_segment davrdan keyingi farq",
            "%",
            None,
            "Trend o‘zgarishini ham hisobga oladi.",
        ),
        column("median_change_pct", Type.number, Role.measure, "Segment medianalari o‘zgarishi", "%"),
        column("alarm_period", Type.date, Role.annotation, "CUSUM signal bergan davr"),
        column("statistic", Type.number, Role.measure, "CUSUM statistikasi signal paytida"),
    ]
    series_cols = [
        column("period", Type.date, Role.dimension, "Davr boshlanishi"),
        seller,
        price_col,
        column(
            "fitted_price", Type.number, Role.measure, "Segment chizig‘i bo‘yicha narx", price_unit, "UZS"
        ),
        column("segment", Type.integer, Role.dimension, "Segment"),
        column("hampel_replaced", Type.boolean, Role.annotation, "Hampel filtri almashtirgan"),
    ]
    cleaned_cols = [
        column("period", Type.date, Role.dimension, "Davr boshlanishi"),
        seller,
        price_col,
        column("local_median_price", Type.number, Role.measure, "Mahalliy mediana narx", price_unit, "UZS"),
        column("deviation_pct", Type.number, Role.measure, "Mahalliy medianadan og‘ish", "%"),
    ]
    diag_cols = [
        seller,
        column("periods", Type.integer, Role.measure, "Davrlar", FREQ_LABEL[req.freq]),
        column("sigma", Type.number, Role.measure, "Shovqin σ̂ (log birlik)"),
        column("penalty", Type.number, Role.measure, "PELT jarimasi β"),
        column("hampel_replaced", Type.integer, Role.measure, "Almashtirilgan alohida sakrashlar", "ta"),
        column("change_points", Type.integer, Role.measure, "Uzilishlar", "ta"),
        column(
            "immaterial_dropped",
            Type.integer,
            Role.measure,
            "Ahamiyatsiz deb olib tashlangan uzilishlar",
            "ta",
        ),
    ]
    segment_rows: list[list[Any]] = []
    change_rows: list[list[Any]] = []
    series_rows: list[list[Any]] = []
    cleaned_rows: list[list[Any]] = []
    diag_rows: list[list[Any]] = []
    jumps: list[float] = []
    for a in analyses:
        s = a.series
        medians = [float(np.median(s.price[f.start : f.end])) for f in a.fits]
        for k, fit in enumerate(a.fits):
            t_start = float(s.index[fit.start])
            jump = median_change = None
            if k > 0:
                jump_log, later_log = robust.shift_size(a.fits[k - 1], fit, t_start, req.min_segment)
                jump = pct(jump_log)
                median_change = num(100.0 * (medians[k] / medians[k - 1] - 1.0), 4)
                dominant = jump_log if abs(jump_log) >= abs(later_log) else later_log
                alarm = a.alarms.get(fit.start)
                jumps.append(jump_log)
                change_rows.append(
                    [
                        s.periods[fit.start],
                        s.seller_inn,
                        "up" if dominant > 0 else "down",
                        jump,
                        pct(later_log),
                        median_change,
                        s.periods[alarm.alarm_position] if alarm else None,
                        num(alarm.statistic, 4) if alarm else None,
                    ]
                )
            segment_rows.append(
                [
                    k + 1,
                    s.seller_inn,
                    s.periods[fit.start],
                    s.periods[fit.end - 1],
                    fit.end - fit.start,
                    num(medians[k], 2),
                    num(math.exp(fit.at(t_start)), 2),
                    num(math.exp(fit.at(float(s.index[fit.end - 1]))), 2),
                    pct(fit.slope),
                    median_change,
                    jump,
                ]
            )
            for i in range(fit.start, fit.end):
                series_rows.append(
                    [
                        s.periods[i],
                        s.seller_inn,
                        num(s.price[i], 2),
                        num(math.exp(fit.at(float(s.index[i]))), 2),
                        k + 1,
                        bool(a.replaced[i]),
                    ]
                )
        for j in np.flatnonzero(a.replaced).tolist():
            cleaned_rows.append(
                [
                    s.periods[j],
                    s.seller_inn,
                    num(s.price[j], 2),
                    num(math.exp(a.local[j]), 2),
                    pct(float(s.log_price[j] - a.local[j])),
                ]
            )
        diag_rows.append(
            [
                s.seller_inn,
                len(s),
                num(a.sigma, 6),
                num(a.penalty, 8) if a.penalty is not None else None,
                int(a.replaced.sum()),
                len(a.change_points),
                len(a.immaterial),
            ]
        )
    lineage: list[str] = []
    for a in analyses:
        starts = [a.series.periods[p] for p in a.change_points]
        for ids in a.series.deal_ids(ctx, starts).values():
            lineage.extend(ids)
    all_periods = [p for s in series_list for p in s.periods]
    observations = sum(s.observations for s in series_list)
    largest = max(jumps, key=abs) if jumps else None
    first_change = min((row[0] for row in change_rows), default=None)
    facts = [
        fact("series_count", "Tahlil qilingan qatorlar", len(analyses), "ta"),
        fact("change_points", "Tuzilmaviy uzilishlar", len(change_rows), "ta"),
        fact("first_change", "Birinchi uzilish davri", first_change),
        fact("largest_jump_pct", "Eng katta sakrash", pct(largest) if largest is not None else None, "%"),
        fact(
            "immaterial_dropped",
            "Ahamiyatsiz deb olib tashlangan uzilishlar",
            sum(len(a.immaterial) for a in analyses),
            "ta",
        ),
        fact(
            "hampel_replaced",
            "Hampel filtri almashtirgan nuqtalar",
            sum(int(a.replaced.sum()) for a in analyses),
            "ta",
        ),
        fact("min_segment", "Eng qisqa segment", req.min_segment, FREQ_LABEL[req.freq]),
    ]
    if len(analyses) == 1:
        facts.append(fact("sigma", "Shovqin σ̂", num(analyses[0].sigma, 6), "log birlik"))
        if analyses[0].penalty is not None:
            facts.append(fact("penalty", "PELT jarimasi β", num(analyses[0].penalty, 8)))
    warnings = [w for w in [thin_period_warning(int(n) for s in series_list for n in s.deals)] if w]
    gaps = sum(int((np.diff(s.index) > 1).sum()) for s in series_list)
    if gaps:
        warnings.append(
            f"Qatorlarda {gaps} ta bo‘shliq bor: segment chizig‘i kalendar vaqtida o‘lchanadi, PELT esa kuzatuvlar "
            "ketma-ketligida qidiradi."
        )
    if dropped:
        warnings.append(f"Narxi nol yoki manfiy {dropped} ta bitim log narx uchun chiqarib tashlandi.")
    quality = QualityReport(
        eligible_observations=observations,
        excluded_observations=dropped,
        exclusion_reasons={"non_positive_price": dropped} if dropped else {},
        coverage={"series": len(series_list), "series_analysed": len(analyses), "periods": len(all_periods)},
        limitations=limitations,
        warnings=warnings,
    )
    tables = [
        table("segments", "Segmentlar va ular orasidagi o‘zgarish", segment_cols, segment_rows),
        table("change_points", "Tuzilmaviy uzilishlar", change_cols, change_rows),
        table("series", "Narx qatori va segment chizig‘i", series_cols, series_rows),
        table("cleaned_points", "Hampel filtri almashtirgan alohida sakrashlar", cleaned_cols, cleaned_rows),
        table("diagnostics", "Qator bo‘yicha parametrlar", diag_cols, diag_rows),
    ]
    refs = [
        source_ref(
            context,
            filters=scope_filters(req),
            observation_ids=lineage,  # deals of the first period of each new segment
            observation_count=observations,
            period_start=min(all_periods) if all_periods else None,
            period_end=max(all_periods) if all_periods else None,
            method_id=spec.method_id,
            method_version=spec.version,
        )
    ]
    return result(bool(analyses), reasons, tables, facts, quality, refs)
