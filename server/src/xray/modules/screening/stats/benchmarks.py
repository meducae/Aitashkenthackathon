"""market_benchmarks: exchange period medians against public reference series where the product mapping is defensible.

A reference series qualifies when `ref.series.product_hint` equals the product key's product id (the snapshot builder
sets the hint only for a defensible mapping) and its data class is compatible: observed-family exchange data meets
observed-family references; a synthetic dataset meets only references of the very same class. The exchange series is
aggregated to the reference's frequency. Levels are compared only when the units match or convert exactly by mass
(t ↔ kg); changes (Δlog) are compared regardless. A reference average is context, never a seller control group."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from xray.contracts.analytics import AnalyticsContext, BenchmarkRequest, Freq, PriceMeasure
from xray.contracts.results import AnalyticResult, QualityReport
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.schemas import OBSERVED_FAMILY, Eligibility
from xray.modules.screening.stats.common import (
    column,
    data_context,
    duck,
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
)
from xray.modules.screening.stats.methods import BENCHMARKS
from xray.modules.screening.stats.series import load_series

KIND = "screening.benchmarks"
TITLE = "Tashqi qatorlarga nisbatan solishtirish"
MIN_COMMON_CHANGES = 6
_MASS_PER_TONNE = {"t": 1.0, "kg": 1000.0, "tonna": 1.0}


def unit_factor(exchange_unit: str, reference_unit: str) -> float | None:
    """Multiplier turning a reference price into the exchange unit (price per t = price per kg × 1000), or None."""
    ref = reference_unit.rsplit("/", 1)[-1].strip().lower()
    exch = exchange_unit.strip().lower()
    if ref == exch:
        return 1.0
    if exch in _MASS_PER_TONNE and ref in _MASS_PER_TONNE:
        return _MASS_PER_TONNE[ref] / _MASS_PER_TONNE[exch]
    return None


def compatible(dataset_class: str, reference_class: str) -> bool:
    if dataset_class in OBSERVED_FAMILY:
        return reference_class in OBSERVED_FAMILY
    return reference_class == dataset_class


def _corr(a: np.ndarray, b: np.ndarray) -> float | None:
    if a.size < 3 or np.std(a) < 1e-12 or np.std(b) < 1e-12:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def market_benchmarks(ctx: AnalyticsContext, req: BenchmarkRequest) -> AnalyticResult:
    product_key = single_product(req)
    context = data_context(ctx, req.dataset_id)
    info = product_info(ctx, req.dataset_id, product_key)
    limitations = exchange_limitations(context)
    limitations.append("Tashqi o‘rtacha narx — kontekst: u sotuvchi uchun nazorat guruhi emas.")
    parameters: dict[str, Any] = {"freq": req.freq.value, "min_common_changes": MIN_COMMON_CHANGES}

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
                eligible=eligible, reasons=reasons, requirements=dict(BENCHMARKS.prerequisites)
            ),
            tables=tables,
            facts=facts,
            quality=quality,
            method=BENCHMARKS.info(parameters),
            source_refs=refs,
            computed_at=now_utc(),
        )

    if info is None:
        reason = f"«{product_key}» mahsulot kaliti «{req.dataset_id}» ma’lumotlar to‘plamida yo‘q."
        return result(False, [reason], [], [], QualityReport(limitations=limitations), [])

    con = duck(ctx)
    candidates = con.execute(
        "SELECT series_id, dataset_id, provenance, label_uz, unit, freq, region_id, district, price_type, source_url"
        " FROM ref.series WHERE product_hint = ? ORDER BY series_id",
        [info.product_id],
    ).fetchall()
    usable = [c for c in candidates if compatible(context.provenance.value, str(c[2]))]
    skipped = [c for c in candidates if c not in usable]
    if skipped:
        limitations.append(
            f"{len(skipped)} ta tashqi qator boshqa ma’lumot sinfida ({', '.join(sorted({str(c[2]) for c in skipped}))}):"
            " sinflar aralashtirilmaydi, shuning uchun solishtirilmadi."
        )
    level_rows: list[list[Any]] = []
    summary_rows: list[list[Any]] = []
    observations = 0
    for series_id, _ref_dataset, ref_class, label, unit, freq_s, region, district, price_type, url in usable:
        freq = Freq(freq_s) if freq_s in Freq.__members__ else req.freq
        exchange, _ = load_series(ctx, req, product_key, freq, PriceMeasure.unit_price, req.seller_inn)
        ex = exchange[0]
        observations += ex.observations
        ex_map = dict(zip(ex.periods, ex.price.tolist(), strict=True))
        ref_obs = con.execute(
            "SELECT period, value FROM ref.observations WHERE series_id = ? AND NOT is_missing AND value > 0"
            " ORDER BY period",
            [series_id],
        ).fetchall()
        factor = unit_factor(info.unit, str(unit))
        ref_map = {p: float(v) for p, v in ref_obs}
        common = sorted(set(ex_map) & set(ref_map))
        for p in common:
            ref_value = ref_map[p] * factor if factor else None
            gap = math.log(ref_value / ex_map[p]) if ref_value else None
            level_rows.append(
                [
                    series_id,
                    p,
                    num(ex_map[p], 2),
                    num(ref_map[p], 4),
                    num(ref_value, 2),
                    pct(gap) if gap is not None else None,
                ]
            )
        # Changes over adjacent periods present in both series.
        ex_idx = dict(zip(ex.periods, ex.index.tolist(), strict=True))
        pairs = [(a, b) for a, b in zip(common[:-1], common[1:], strict=True) if ex_idx[b] - ex_idx[a] == 1]
        d_ex = np.array([math.log(ex_map[b] / ex_map[a]) for a, b in pairs])
        d_ref = np.array([math.log(ref_map[b] / ref_map[a]) for a, b in pairs])
        corr = _corr(d_ex, d_ref) if len(pairs) >= MIN_COMMON_CHANGES else None
        lead = None
        if len(pairs) >= MIN_COMMON_CHANGES + 1:
            lead = _corr(
                d_ex[:-1], d_ref[1:]
            )  # exchange change followed by the reference change one period later
        gaps = [r[5] for r in level_rows if r[0] == series_id and r[5] is not None]
        summary_rows.append(
            [
                series_id,
                label,
                ref_class,
                price_type,
                unit,
                freq_s,
                region,
                district,
                len(common),
                len(pairs),
                num(corr, 4),
                num(lead, 4),
                num(float(np.median(gaps)), 4) if gaps else None,
                "birliklar mos" if factor else "birliklar mos emas: faqat o‘zgarishlar solishtirildi",
                url,
            ]
        )
    eligible = any(r[9] >= MIN_COMMON_CHANGES for r in summary_rows)
    reasons: list[str] = []
    if not candidates:
        reasons.append(
            f"«{info.product_id}» mahsuloti uchun moslashtirilgan tashqi qator yo‘q (ref.series.product_hint)."
        )
    elif not usable:
        reasons.append("Moslashtirilgan tashqi qatorlar boshqa ma’lumot sinfida: solishtirish mumkin emas.")
    elif not eligible:
        reasons.append(
            f"Umumiy ketma-ket o‘zgarishlar {MIN_COMMON_CHANGES} tadan kam: korrelyatsiya baholanmadi."
        )
    summary_cols = [
        column("series_id", Type.string, Role.identifier, "Tashqi qator"),
        column("label", Type.string, Role.dimension, "Nomi"),
        column("data_class", Type.string, Role.annotation, "Ma’lumot sinfi"),
        column("price_type", Type.string, Role.annotation, "Narx turi"),
        column("unit", Type.string, Role.annotation, "Birlik"),
        column("freq", Type.string, Role.annotation, "Chastota"),
        column("region_id", Type.string, Role.annotation, "Hudud"),
        column("district", Type.string, Role.annotation, "Tuman"),
        column("common_periods", Type.integer, Role.measure, "Umumiy davrlar", "ta"),
        column("common_changes", Type.integer, Role.measure, "Umumiy ketma-ket o‘zgarishlar", "ta"),
        column(
            "change_correlation", Type.number, Role.measure, "O‘zgarishlar korrelyatsiyasi (bir davr)", None
        ),
        column(
            "lead_correlation",
            Type.number,
            Role.measure,
            "Birja o‘zgarishi → keyingi davrda tashqi qator",
            None,
        ),
        column("median_gap_pct", Type.number, Role.measure, "Tashqi qator birjadan yuqori (mediana)", "%"),
        column("comparability", Type.string, Role.annotation, "Taqqoslanuvchanlik"),
        column("source_url", Type.string, Role.annotation, "Manba"),
    ]
    level_cols = [
        column("series_id", Type.string, Role.identifier, "Tashqi qator"),
        column("period", Type.date, Role.dimension, "Davr boshlanishi"),
        column("exchange_price", Type.number, Role.measure, "Birja medianasi", info.price_unit_label, "UZS"),
        column("reference_value", Type.number, Role.measure, "Tashqi qator qiymati (o‘z birligida)"),
        column(
            "reference_in_exchange_unit",
            Type.number,
            Role.measure,
            "Tashqi qator (birja birligida)",
            info.price_unit_label,
            "UZS",
        ),
        column("gap_pct", Type.number, Role.measure, "Tashqi qator birjadan farqi", "%"),
    ]
    facts = [
        fact("references_matched", "Moslashtirilgan tashqi qatorlar", len(candidates), "ta"),
        fact("references_compared", "Solishtirilgan (mos sinf)", len(usable), "ta"),
        fact("references_other_class", "Boshqa sinf (solishtirilmagan)", len(skipped), "ta"),
    ]
    quality = QualityReport(
        eligible_observations=observations,
        coverage={"references": len(usable)},
        limitations=limitations,
    )
    refs = [
        source_ref(
            context,
            filters=scope_filters(req),
            observation_ids=[],
            observation_count=observations,
            period_start=min((r[1] for r in level_rows), default=None),
            period_end=max((r[1] for r in level_rows), default=None),
            method_id=BENCHMARKS.method_id,
            method_version=BENCHMARKS.version,
        )
    ]
    tables = [
        table("references", "Tashqi qatorlar", summary_cols, summary_rows),
        table("levels", "Davrlar bo‘yicha darajalar", level_cols, level_rows),
    ]
    return result(eligible, reasons, tables, facts, quality, refs)
