"""data_contamination: the same period statistics with and without quarantined (low-quality) records.

Population A: eligible deals (realized, accepted or accepted with limitations). Population B: every realized deal
except `rejected` ones (reliability=all). Rejected deals are verified invalid and never enter either population. The
request's own `reliability` is ignored: this service always compares both."""

from __future__ import annotations

from typing import Any

from xray.contracts.analytics import AnalyticsContext, ContaminationRequest, Reliability
from xray.contracts.results import AnalyticResult, QualityReport
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.schemas import Eligibility
from xray.modules.screening.stats.common import (
    FREQ_LABEL,
    MEASURE_LABEL,
    PERIOD_COLUMN,
    PRICE_COLUMN,
    RELIABILITY_SQL,
    column,
    data_context,
    deal_filter,
    duck,
    exchange_limitations,
    fact,
    now_utc,
    num,
    product_info,
    scope_filters,
    single_product,
    source_ref,
    table,
)
from xray.modules.screening.stats.methods import CONTAMINATION

KIND = "screening.contamination"
TITLE = "Sifatsiz yozuvlarning natijaga ta’siri"
MATERIAL_SHIFT_PCT = 1.0


def _shift(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or a == 0:
        return None
    return num(100.0 * (b / a - 1.0), 4)


def data_contamination(ctx: AnalyticsContext, req: ContaminationRequest) -> AnalyticResult:
    product_key = single_product(req)
    context = data_context(ctx, req.dataset_id)
    info = product_info(ctx, req.dataset_id, product_key)
    limitations = exchange_limitations(context)
    parameters = {
        "freq": req.freq.value,
        "measure": req.measure.value,
        "population_a": "eligible",
        "population_b": "all (realized, not rejected)",
        "material_shift_pct": MATERIAL_SHIFT_PCT,
    }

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
                eligible=eligible, reasons=reasons, requirements=dict(CONTAMINATION.prerequisites)
            ),
            tables=tables,
            facts=facts,
            quality=quality,
            method=CONTAMINATION.info(parameters),
            source_refs=refs,
            computed_at=now_utc(),
        )

    if info is None:
        reason = f"«{product_key}» mahsulot kaliti «{req.dataset_id}» ma’lumotlar to‘plamida yo‘q."
        return result(False, [reason], [], [], QualityReport(limitations=limitations), [])

    period = PERIOD_COLUMN[req.freq]
    price = PRICE_COLUMN[req.measure]
    wide = deal_filter(req.model_copy(update={"reliability": Reliability.all}), product_key, req.freq)
    con = duck(ctx)
    rows = con.execute(
        f"""SELECT {period},
                   count(*) FILTER (WHERE eligible),
                   count(*),
                   median({price}) FILTER (WHERE eligible),
                   median({price}),
                   avg({price}) FILTER (WHERE eligible),
                   avg({price}),
                   max({price}) FILTER (WHERE NOT eligible)
            FROM norm.deals WHERE {wide.sql} AND {price} > 0 GROUP BY 1 ORDER BY 1""",
        wide.params,
    ).fetchall()
    states = con.execute(
        f"SELECT reliability_state, count(*) FROM norm.deals WHERE {wide.sql} AND NOT eligible GROUP BY 1 ORDER BY 1",
        wide.params,
    ).fetchall()
    codes = con.execute(
        f"SELECT code, count(*) FROM (SELECT unnest(limitation_codes) AS code FROM norm.deals"
        f" WHERE {wide.sql} AND NOT eligible) GROUP BY 1 ORDER BY 1",
        wide.params,
    ).fetchall()
    all_sql = RELIABILITY_SQL[Reliability.all]
    assert wide.sql.count(all_sql) == 1  # the rejected count uses the same scope with the opposite state
    rejected_sql = wide.sql.replace(all_sql, "is_realized AND reliability_state = 'rejected'")
    rejected_row = con.execute(
        f"SELECT count(*) FROM norm.deals WHERE {rejected_sql}", wide.params
    ).fetchone()
    rejected = int(rejected_row[0]) if rejected_row else 0
    excluded_ids = [
        str(r[0])
        for r in con.execute(
            f"SELECT deal_id FROM norm.deals WHERE {wide.sql} AND NOT eligible ORDER BY deal_id LIMIT 500",
            wide.params,
        ).fetchall()
    ]
    out: list[list[Any]] = []
    affected = 0
    max_median = max_mean = 0.0
    for p, n_a, n_b, med_a, med_b, mean_a, mean_b, worst in rows:
        med_shift = _shift(med_a, med_b)
        mean_shift = _shift(mean_a, mean_b)
        if n_b > n_a:
            affected += 1
        max_median = max(max_median, abs(med_shift or 0.0))
        max_mean = max(max_mean, abs(mean_shift or 0.0))
        out.append(
            [
                p,
                int(n_a),
                int(n_b),
                int(n_b - n_a),
                num(med_a, 2),
                num(med_b, 2),
                med_shift,
                num(mean_a, 2),
                num(mean_b, 2),
                mean_shift,
                num(worst, 2),
            ]
        )
    unit = info.price_unit_label
    cols = [
        column("period", Type.date, Role.dimension, "Davr boshlanishi"),
        column("deals_eligible", Type.integer, Role.measure, "Yaroqli bitimlar", "bitim"),
        column("deals_all", Type.integer, Role.measure, "Barcha amalga oshgan (rad etilganlarsiz)", "bitim"),
        column("deals_excluded", Type.integer, Role.measure, "Yaroqli populyatsiyadan chiqarilgan", "bitim"),
        column("median_eligible", Type.number, Role.measure, "Mediana (yaroqli)", unit, "UZS"),
        column("median_all", Type.number, Role.measure, "Mediana (barchasi)", unit, "UZS"),
        column("median_shift_pct", Type.number, Role.measure, "Mediana farqi", "%"),
        column("mean_eligible", Type.number, Role.measure, "O‘rtacha (yaroqli)", unit, "UZS"),
        column("mean_all", Type.number, Role.measure, "O‘rtacha (barchasi)", unit, "UZS"),
        column("mean_shift_pct", Type.number, Role.measure, "O‘rtacha farqi", "%"),
        column(
            "max_excluded_price",
            Type.number,
            Role.measure,
            "Chiqarilganlar ichidagi eng katta narx",
            unit,
            "UZS",
        ),
    ]
    state_cols = [
        column("reliability_state", Type.string, Role.dimension, "Ishonchlilik holati"),
        column("deals", Type.integer, Role.measure, "Bitimlar", "bitim"),
    ]
    code_cols = [
        column("limitation_code", Type.string, Role.dimension, "Sifat qoidasi"),
        column("deals", Type.integer, Role.measure, "Bitimlar", "bitim"),
    ]
    n_a = sum(r[1] for r in out)
    n_b = sum(r[2] for r in out)
    sensitive = max_median >= MATERIAL_SHIFT_PCT
    facts = [
        fact("deals_eligible", "Yaroqli bitimlar", n_a, "bitim"),
        fact("deals_excluded", "Chiqarilgan (karantin va cheklangan)", n_b - n_a, "bitim"),
        fact("deals_rejected", "Rad etilgan (hech qachon kiritilmaydi)", rejected, "bitim"),
        fact("periods_affected", "Chiqarilgan yozuvi bor davrlar", affected, FREQ_LABEL[req.freq]),
        fact("max_median_shift_pct", "Medianadagi eng katta farq", num(max_median, 4), "%"),
        fact("max_mean_shift_pct", "O‘rtachadagi eng katta farq", num(max_mean, 4), "%"),
        fact("median_sensitive", "Mediana sezgir (≥ 1 %)", sensitive),
    ]
    warnings = []
    if max_mean >= MATERIAL_SHIFT_PCT and not sensitive:
        warnings.append(
            "O‘rtacha chiqarilgan yozuvlarga sezgir, mediana esa yo‘q: o‘rtachaga asoslangan ko‘rsatkichlarni faqat "
            "yaroqli bitimlarda hisoblang."
        )
    quality = QualityReport(
        eligible_observations=n_a,
        excluded_observations=n_b - n_a,
        exclusion_reasons={str(s): int(c) for s, c in states},
        coverage={"periods": len(out), "periods_affected": affected},
        limitations=limitations,
        warnings=warnings,
    )
    periods = [r[0] for r in out]
    refs = [
        source_ref(
            context,
            filters={**scope_filters(req), "reliability": "eligible vs all"},
            observation_ids=excluded_ids,
            observation_count=n_b,
            period_start=min(periods) if periods else None,
            period_end=max(periods) if periods else None,
            method_id=CONTAMINATION.method_id,
            method_version=CONTAMINATION.version,
        )
    ]
    tables = [
        table("periods", f"Davr statistikasi: {MEASURE_LABEL[req.measure]}", cols, out),
        table("states", "Chiqarilgan bitimlar holati", state_cols, [[s, int(c)] for s, c in states]),
        table("rules", "Chiqarilgan bitimlar sifat qoidalari", code_cols, [[s, int(c)] for s, c in codes]),
    ]
    reasons = [] if out else ["Tanlangan doirada narxi musbat bitim yo‘q."]
    return result(bool(out), reasons, tables, facts, quality, refs)
