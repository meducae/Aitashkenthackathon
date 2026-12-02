"""H04 (offered supply reduction) and H13 (auction premium): exchange and wholesale quantities and auction prices of
the event's own series, against the event's pre-event baseline."""

from __future__ import annotations

from datetime import date

import numpy as np

from xray.contracts.hypotheses import DateRange, HypothesisVersionOut, OpenRef
from xray.modules.hypotheses.evaluators.base import (
    EVENT_OBSERVATIONS,
    MATERIAL_PCT,
    Draft,
    EvalContext,
    Link,
    Metric,
    Outcome,
    Spread,
    Test,
    estimate_class,
    evaluated,
    insufficient,
    parameter,
    requirement,
)

PERIOD_SQL = {
    "day": "obs_date",
    "week": "CAST(date_trunc('week', obs_date) AS DATE)",
    "month": "CAST(date_trunc('month', obs_date) AS DATE)",
}
MAD_FLOOR_PP = 0.5  # a baseline of identical premiums still needs a 1.5 p.p. excess to count as unusual
MAD_K = 3.0


# Code version of every method this module implements; seeding refuses a registry version whose method_version differs.
METHODS = {"supply.co_movement": "1.0.0", "auction.premium_baseline": "1.0.0"}


def _window_text(ctx: EvalContext) -> str:
    return f"{ctx.info.coverage_start} – {ctx.info.coverage_end}"


def supply(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e = ctx.event
    min_periods = int(parameter(version, "H04.R3", "min_periods"))
    quantile = float(parameter(version, "H04.R3", "drop_quantile"))
    entity_sql, params = "", [e.source_dataset_ids[0], e.product_key, e.observation_end]
    if e.owner_verification != "aggregate" and e.enterprise_ids:
        entity_sql = f" AND entity_id IN ({', '.join('?' for _ in e.enterprise_ids)})"
        params.extend(e.enterprise_ids)
    rows = ctx.con.execute(
        f"SELECT {PERIOD_SQL[e.observation_frequency]} AS period, sum(offered_qty), sum(sold_qty),"
        " count(offered_qty), count(sold_qty), count(*), min(unit), max(unit)"
        " FROM obs.supply_observations WHERE dataset_id = ? AND product_key = ? AND obs_date <= ?"
        f"{entity_sql} GROUP BY 1 ORDER BY 1",
        params,
    ).fetchall()
    doc = requirement(version, "H04.R4", False, "korxona zaxira va taklif ma’lumoti snapshotda yo‘q")
    if not rows:
        return insufficient(
            "Hodisa mahsuloti va sotuvchilari uchun miqdor kuzatuvlari yo‘q.",
            [
                requirement(version, "H04.R1", False, "obs.supply_observations da qator yo‘q"),
                requirement(version, "H04.R2", False, "taklif miqdori yo‘q"),
                requirement(version, "H04.R3", False, "tarix yo‘q"),
                doc,
            ],
        )
    units = {str(r[6]) for r in rows} | {str(r[7]) for r in rows}
    if len(units) > 1:
        return insufficient(
            f"Miqdor birliklari aralash ({', '.join(sorted(units))}): yig‘ib bo‘lmaydi.",
            [
                requirement(version, "H04.R1", False, "birliklar aralash"),
                requirement(version, "H04.R2", False, "birliklar aralash"),
                requirement(version, "H04.R3", False, "birliklar aralash"),
                doc,
            ],
        )
    offered = all(int(r[3]) == int(r[5]) for r in rows)  # every row carries offered_qty
    column = 1 if offered else 2
    first = e.observation_start
    pre = [(r[0], float(r[column])) for r in rows if r[0] < first and r[column] is not None]
    inside = [
        (r[0], float(r[column])) for r in rows if first <= r[0] <= e.observation_end and r[column] is not None
    ]
    reqs = [
        requirement(version, "H04.R1", True, f"{sum(int(r[5]) for r in rows)} ta miqdor qatori"),
        requirement(
            version,
            "H04.R2",
            offered,
            "taklif qilingan miqdor bor" if offered else "faqat sotilgan miqdor: taklif va talab ajralmaydi",
        ),
    ]
    if len(pre) < min_periods or not inside:
        detail = f"hodisagacha miqdorli davrlar: {len(pre)} (kerak: {min_periods}); oynada: {len(inside)}"
        return insufficient(
            f"Miqdor tarixi yetarli emas: {detail}. To‘plam qamrovi: {_window_text(ctx)}.",
            [*reqs, requirement(version, "H04.R3", False, detail), doc],
        )
    reqs.append(requirement(version, "H04.R3", True, f"hodisagacha {len(pre)} davr"))
    reqs.append(doc)
    base = np.array([v for _, v in pre])
    low = float(np.quantile(base, quantile))
    mid = float(np.median(base))
    level = float(np.mean([v for _, v in inside]))
    change = 100.0 * (level / mid - 1.0) if mid > 0 else None
    rising = e.percentage_change >= MATERIAL_PCT
    measure = "offered_qty" if offered else "sold_qty"
    key = f"test:supply:{measure}"
    draft = Draft(
        key=key,
        kind="analytic_result",
        data_class=estimate_class(ctx.data_class),
        title_uz="Taklif qilingan miqdor va bazaviy taqsimot"
        if offered
        else "Sotilgan miqdor va bazaviy taqsimot",
        values={
            "measure": measure,
            "baseline_periods": len(pre),
            "baseline_median": round(mid, 6),
            "baseline_low_quantile": round(low, 6),
            "event_mean": round(level, 6),
            "event_change_vs_median_pct": None if change is None else round(change, 6),
            "price_change_pct": e.percentage_change,
        },
        units={
            "baseline_median": str(rows[0][6]),
            "baseline_low_quantile": str(rows[0][6]),
            "event_mean": str(rows[0][6]),
            "event_change_vs_median_pct": "%",
            "price_change_pct": "%",
        },
        dataset_id=e.source_dataset_ids[0],
        period=DateRange(start=pre[0][0], end=e.observation_end),
        method_id=version.method_id,
        method_version=version.method_version,
        parameters={"min_periods": min_periods, "drop_quantile": quantile},
        open_ref=OpenRef(kind="lineage", dataset_id=e.source_dataset_ids[0]),
        derived_from=[EVENT_OBSERVATIONS],
    )
    if level < low and rising:
        verdict = (
            "SUPPORTING_EVIDENCE",
            "SUPPORTS",
            "supports",
            f"Hodisa oynasidagi miqdor bazaviy {int(quantile * 100)}-persentildan past, narx esa o‘sgan.",
        )
    elif level >= mid and rising:
        verdict = (
            "CONTRADICTING_EVIDENCE",
            "CONTRADICTS",
            "contradicts",
            "Miqdor bazaviy medianadan kam emas, narx esa o‘sgan.",
        )
    else:
        verdict = (
            "INCONCLUSIVE",
            "UNRESOLVED",
            "inconclusive",
            "Miqdor bazaviy taqsimot ichida yoki narx sezilarli o‘smagan.",
        )
    assessment, relationship, outcome, reason = verdict
    limitations = []
    if not offered:
        limitations.append(
            "Faqat sotilgan miqdor: taklif qisqarishi, savdo va qondirilmagan talab ajralmaydi."
        )
        if assessment != "INCONCLUSIVE":
            reason = f"{reason} Faqat sotilgan miqdor bo‘lgani uchun natija noaniq."
            assessment, relationship, outcome = "INCONCLUSIVE", "UNRESOLVED", "inconclusive"
    test = Test(
        "H04.supply_drop",
        "Taklif qisqarishi",
        version.method_id,
        version.method_version,
        outcome,
        {
            "event_change_vs_median_pct": draft.values["event_change_vs_median_pct"],
            "baseline_periods": len(pre),
        },
        reason,
        [key],
    )
    metrics = [
        Metric(
            "event_change_vs_median_pct",
            "Miqdorning bazaviy medianadan farqi",
            draft.values["event_change_vs_median_pct"],
            key,
            "%",
        )
    ]
    spreads = [
        Spread(
            "sensitivity_range",
            f"Bazaviy {int(quantile * 100)}-persentil va mediana",
            round(low, 6),
            round(mid, 6),
            unit=str(rows[0][6]),
            key=key,
        )
    ]
    return evaluated(
        assessment,
        reason,
        reqs,
        drafts=[draft],
        links=[Link(key, relationship)],
        tests=[test],
        metrics=metrics,
        uncertainty=spreads,
        limitations_uz=limitations,
        datasets_read={e.source_dataset_ids[0]},
    )


def _premiums(ctx: EvalContext) -> list[tuple[date, float]]:
    """Daily median of per-seller premiums executed / initial_offered − 1 (percent) on paired seller-days."""
    e = ctx.event
    entity_sql, params = "", [e.source_dataset_ids[0], e.product_key, e.observation_end]
    if e.enterprise_ids and e.owner_verification != "aggregate":
        entity_sql = f" AND entity_id IN ({', '.join('?' for _ in e.enterprise_ids)})"
        params.extend(e.enterprise_ids)
    rows = ctx.con.execute(
        "WITH p AS (SELECT entity_id, obs_date, median(price_value) FILTER (WHERE price_type = 'initial_offered') AS s,"
        " median(price_value) FILTER (WHERE price_type = 'executed') AS x FROM obs.price_observations"
        " WHERE dataset_id = ? AND product_key = ? AND eligible AND price_value > 0 AND obs_date <= ?"
        f"{entity_sql} GROUP BY 1, 2)"
        " SELECT obs_date, median(100 * (x / s - 1)) FROM p WHERE s IS NOT NULL AND x IS NOT NULL GROUP BY 1 ORDER BY 1",
        params,
    ).fetchall()
    return [(r[0], float(r[1])) for r in rows]


def _initial_change(ctx: EvalContext) -> float | None:
    e = ctx.event
    rows = ctx.con.execute(
        "SELECT obs_date, median(price_value) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
        " AND price_type = 'initial_offered' AND eligible AND price_value > 0 AND obs_date <= ? GROUP BY 1 ORDER BY 1",
        [e.source_dataset_ids[0], e.product_key, e.observation_end],
    ).fetchall()
    before = [float(r[1]) for r in rows if r[0] < e.observation_start]
    inside = [float(r[1]) for r in rows if e.observation_start <= r[0] <= e.observation_end]
    if not before or not inside:
        return None
    return 100.0 * (inside[-1] / before[-1] - 1.0)


def auction_premium(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e = ctx.event
    min_days = int(parameter(version, "H13.R2", "min_baseline_days"))
    days = _premiums(ctx)
    pre = [v for d, v in days if d < e.observation_start]
    inside = [v for d, v in days if e.observation_start <= d <= e.observation_end]
    r1 = requirement(
        version,
        "H13.R1",
        bool(days),
        f"juftlangan sotuvchi-kunlar: {len(days)} kun"
        if days
        else "initial_offered va executed juftligi yo‘q",
    )
    if len(pre) < min_days or not inside:
        detail = f"hodisagacha juftlangan kunlar: {len(pre)} (kerak: {min_days}); oynada: {len(inside)}"
        return insufficient(
            f"Auksion ustamasi bazasi yetarli emas: {detail}. To‘plam qamrovi: {_window_text(ctx)}.",
            [r1, requirement(version, "H13.R2", False, detail)],
        )
    base = np.array(pre)
    mid = float(np.median(base))
    mad = max(float(np.median(np.abs(base - mid))), MAD_FLOOR_PP)
    event_premium = float(np.median(inside))
    threshold = mid + MAD_K * mad
    initial = _initial_change(ctx)
    key = "test:auction_premium"
    draft = Draft(
        key=key,
        kind="analytic_result",
        data_class=estimate_class(ctx.data_class),
        title_uz="Auksion ustamasi (bajarilgan / boshlang‘ich narx) va bazaviy taqsimot",
        values={
            "baseline_days": len(pre),
            "baseline_median_pct": round(mid, 6),
            "baseline_mad_pp": round(mad, 6),
            "threshold_pct": round(threshold, 6),
            "event_premium_pct": round(event_premium, 6),
            "initial_offered_change_pct": None if initial is None else round(initial, 6),
        },
        units={
            "baseline_median_pct": "%",
            "baseline_mad_pp": "p.p.",
            "threshold_pct": "%",
            "event_premium_pct": "%",
            "initial_offered_change_pct": "%",
        },
        dataset_id=e.source_dataset_ids[0],
        method_id=version.method_id,
        method_version=version.method_version,
        parameters={"min_baseline_days": min_days, "mad_k": MAD_K, "mad_floor_pp": MAD_FLOOR_PP},
        open_ref=OpenRef(kind="lineage", dataset_id=e.source_dataset_ids[0]),
        derived_from=[EVENT_OBSERVATIONS],
    )
    if event_premium > threshold:
        verdict = (
            "SUPPORTING_EVIDENCE",
            "SUPPORTS",
            "supports",
            f"Hodisa ustamasi {event_premium:.2f} % bazaviy mediana + {MAD_K:g} MAD ({threshold:.2f} %) dan yuqori.",
        )
    elif initial is not None and initial >= MATERIAL_PCT:
        verdict = (
            "CONTRADICTING_EVIDENCE",
            "CONTRADICTS",
            "contradicts",
            f"Ustama bazaviy taqsimot ichida; narx o‘sishi boshlang‘ich narxda ({initial:.2f} %).",
        )
    else:
        verdict = (
            "INCONCLUSIVE",
            "UNRESOLVED",
            "inconclusive",
            "Ustama bazaviy taqsimot ichida, boshlang‘ich narx ham sezilarli o‘zgarmagan.",
        )
    assessment, relationship, outcome, reason = verdict
    test = Test(
        "H13.premium",
        "Auksion ustamasi bazaga nisbatan",
        version.method_id,
        version.method_version,
        outcome,
        {"event_premium_pct": round(event_premium, 6), "threshold_pct": round(threshold, 6)},
        reason,
        [key],
    )
    return evaluated(
        assessment,
        reason,
        [r1, requirement(version, "H13.R2", True, f"hodisagacha {len(pre)} juftlangan kun")],
        drafts=[draft],
        links=[Link(key, relationship)],
        tests=[test],
        metrics=[Metric("event_premium_pct", "Hodisa ustamasi", round(event_premium, 6), key, "%")],
        uncertainty=[
            Spread(
                "sensitivity_range",
                "Bazaviy mediana va chegara",
                round(mid, 6),
                round(threshold, 6),
                unit="%",
                key=key,
            )
        ],
        datasets_read={e.source_dataset_ids[0]},
    )
