"""H01 (wholesale cost shock), H02 (exchange rate), H03 (inflation) and H05 (seasonality) read one price explanation
run (explanation.engine.explain, trained on pre-event data only) on the as-of view. The four factor contributions come
from one joint model: each contribution item derives from the model run, so the engine marks them dependent and never
counts them as separate confirmations (scenario 10)."""

from __future__ import annotations

import math
from collections import Counter
from datetime import date, timedelta
from typing import Any

import numpy as np

from xray.contracts.dna import DEFAULT_DRIVERS, ExplanationRequest, FactorOut
from xray.contracts.hypotheses import (
    DataRequirementState,
    DateRange,
    HypothesisVersionOut,
    ModelReference,
    OpenRef,
)
from xray.core.errors import ApiError
from xray.modules.explanation.engine import MODEL_VERSION, Explanation, explain
from xray.modules.hypotheses.canonical import sha256_of
from xray.modules.hypotheses.evaluators.base import (
    EVENT_OBSERVATIONS,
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
    requirement,
)
from xray.modules.screening.stats.obs_series import (
    SeriesKey,
    grid_for,
    load_entity_series,
    load_market_series,
    period_of,
)

FACTOR_OF = {"H01": "wholesale_price", "H02": "usd_uzs", "H03": "inflation", "H05": "seasonality"}
STATE = {
    "supported_by_available_data": ("SUPPORTING_EVIDENCE", "SUPPORTS", "supports"),
    "consistent_with_available_data": ("CONSISTENT_WITH_AVAILABLE_DATA", "CONSISTENT_WITH", "consistent"),
    "contradicted_by_available_data": ("CONTRADICTING_EVIDENCE", "CONTRADICTS", "contradicts"),
    "insufficient_evidence": ("INCONCLUSIVE", "UNRESOLVED", "inconclusive"),
}
MIN_DAY_COVERAGE = 0.5
METHOD_VERSION = "1.1.0"  # 1.1.0: no factor reading without a defensible attribution; the spans-zero wording
# An evaluated reading, not missing data: the factor's interval spans zero and does not point with the move.
SPANS_ZERO_UZ = (
    "hissa oralig‘i nolni qamraydi va narx harakati yo‘nalishini ko‘rsatmaydi, xulosa chiqarib bo‘lmaydi"
)
NO_ATTRIBUTION_UZ = (
    "narx izohi o‘zgarishni omillarga taqsimlamaydi, chunki model namunadan tashqari prognozda drift modelidan "
    "aniqroq emas; omil hissasi talqin qilinmaydi va xulosa chiqarib bo‘lmaydi"
)
# Code version of every method this module implements; seeding refuses a registry version whose method_version differs.
METHODS = {
    f"explanation.{name}": METHOD_VERSION
    for name in ("wholesale_pass_through", "exchange_rate_pass_through", "inflation", "seasonal_profile")
}


def _cpi_available(ctx: EvalContext) -> bool:
    row = ctx.con.execute(
        "SELECT count(*) FROM obs.factor_observations WHERE factor_id = 'cpi' OR factor_id LIKE 'cpi\\_%' ESCAPE '\\'"
    ).fetchone()
    return bool(row and row[0])


def run_explanation(ctx: EvalContext) -> Explanation | ApiError:
    """One explanation per hypothesis run, cached in the context."""
    if "explanation" in ctx.cache:
        return ctx.cache["explanation"]
    e = ctx.event
    drivers = list(DEFAULT_DRIVERS) + (["inflation"] if _cpi_available(ctx) else [])
    request = ExplanationRequest(
        dataset_id=e.source_dataset_ids[0],
        product_key=e.product_key,
        entity_id=e.enterprise_ids[0] if len(e.enterprise_ids) == 1 else None,
        price_type=e.price_type,
        event_start=e.observation_start,
        event_end=e.observation_end,
        drivers=drivers,
    )
    result: Explanation | ApiError
    try:
        result = explain(ctx.view.context, request)
    except ApiError as exc:
        result = exc
    if isinstance(result, Explanation) and ctx.store_explanation is not None:
        stored = ctx.store_explanation(result)
        ctx.cache["explanation_id"] = stored
    ctx.cache["explanation"] = result
    ctx.cache["explanation_request"] = request
    return result


def _model_key(ctx: EvalContext) -> str:
    request = ctx.cache["explanation_request"]
    return "model:explanation:" + sha256_of([request.model_dump(mode="json"), ctx.as_of, ctx.run_key])[:24]


def _model_draft(ctx: EvalContext, ex: Explanation) -> Draft:
    out = ex.out
    pi = out.prediction_interval
    explanation_id = ctx.cache.get("explanation_id")
    return Draft(
        key=_model_key(ctx),
        kind="analytic_result",
        data_class=estimate_class(ctx.data_class),
        title_uz="Narx izohi modeli (hodisagacha ma’lumotda baholangan)",
        values={
            "observed_change_pct": out.observed_change_pct,
            "expected_change_pct": out.expected_change_pct,
            "residual_change_pct": out.residual_change_pct,
            "prediction_low_pct": pi.ci_low if pi else None,
            "prediction_high_pct": pi.ci_high if pi else None,
            "decomposition_valid": out.decomposition_valid,
            "freq": str(ex.scope.get("freq")),
            "lags": ex.model_spec.get("lags"),
        },
        units=dict.fromkeys(
            (
                "observed_change_pct",
                "expected_change_pct",
                "residual_change_pct",
                "prediction_low_pct",
                "prediction_high_pct",
            ),
            "%",
        ),
        dataset_id=ctx.event.source_dataset_ids[0],
        observation_ids=list(ctx.event.source_observation_ids),
        observation_count=ctx.event.source_observation_count,
        period=DateRange(start=ctx.event.baseline_period.start, end=ctx.event.observation_end),
        method_id="explanation.explain",
        method_version=MODEL_VERSION,
        model_version=out.model_version,
        parameters={
            "drivers": list(ex.model_spec.get("drivers_requested", [])),
            "training_end": ex.model_spec.get("training_end"),
        },
        limitations_uz=list(out.limitations),
        open_ref=OpenRef(kind="price_explanation", id=explanation_id)
        if explanation_id
        else OpenRef(kind="none"),
        derived_from=[EVENT_OBSERVATIONS],
    )


def _factor(ex: Explanation, name: str) -> FactorOut | None:
    return next((f for f in ex.out.factors if f.factor == name), None)


def _driver_key(name: str, details: dict[str, Any]) -> str:
    return f"series:{name}:{details.get('source') or details.get('factor_id') or ''}:{details.get('price_type') or ''}"


def _driver_draft(ctx: EvalContext, name: str, factor: FactorOut) -> Draft:
    details = factor.details
    sources = [s.strip() for s in str(details.get("source") or "").split(",") if s.strip()]
    return Draft(
        key=_driver_key(name, details),
        kind="source_observations",
        data_class=ctx.data_class,
        title_uz=f"Omil qatori: {details.get('label_uz', name)}",
        values={
            "driver_event_change_pct": details.get("driver_event_change_pct"),
            "price_type": details.get("price_type"),
            "factor_id": details.get("factor_id"),
        },
        units={"driver_event_change_pct": "%"},
        dataset_id=sources[0] if len(sources) == 1 else None,
        method_id="explanation.driver_series",
        method_version=MODEL_VERSION,
        open_ref=OpenRef(kind="lineage", dataset_id=sources[0] if sources else None),
    )


def _model_reference(ctx: EvalContext, ex: Explanation) -> ModelReference:
    training_end = ex.model_spec.get("training_end")
    window = None
    if training_end:
        window = DateRange(start=ctx.event.baseline_period.start, end=date.fromisoformat(str(training_end)))
    return ModelReference(
        kind="price_explanation",
        id=ctx.cache.get("explanation_id"),
        model_version=ex.out.model_version,
        fit_window=window,
        diagnostics={
            k: v for k, v in ex.out.diagnostics.items() if isinstance(v, int | float | str) or v is None
        },
    )


def _wholesale_coverage(ctx: EvalContext, factor: FactorOut, freq: str) -> list[str]:
    """Periods of the wholesale driver observed on fewer than half their trading days (daily source aggregated to
    weeks or months): such a period is missing, never filled. Returns the under-covered period starts."""
    if freq == "day":
        return []
    price_type = factor.details.get("price_type")
    sources = [s.strip() for s in str(factor.details.get("source") or "").split(",") if s.strip()]
    if not price_type or not sources:
        return []
    marks = ", ".join("?" for _ in sources)
    rows = ctx.con.execute(
        f"SELECT dataset_id, obs_date FROM obs.price_observations WHERE dataset_id IN ({marks}) AND product_id = ?"
        " AND price_type = ? AND freq = 'day' AND eligible AND price_value > 0 AND obs_date <= ? GROUP BY 1, 2",
        [*sources, ctx.event.product_id, price_type, ctx.event.observation_end],
    ).fetchall()
    if not rows:
        return []
    observed: dict[date, set[date]] = {}
    for _, day in rows:
        observed.setdefault(period_of(day, freq), set()).add(day)
    from xray.modules.screening.stats.obs_series import dataset_info

    info = dataset_info(ctx.con, sources[0])
    grid = grid_for(ctx.con, info, "day") if info else None
    low: list[str] = []
    for start, days in sorted(observed.items()):
        end = (
            (start + timedelta(days=6))
            if freq == "week"
            else ((start + timedelta(days=32)).replace(day=1) - timedelta(days=1))
        )
        end = min(end, ctx.as_of)
        expected = grid.expected_periods(start, end) if grid else 0
        if expected and len(days) / expected < MIN_DAY_COVERAGE:
            low.append(start.isoformat())
    return low


def _season_counts(ctx: EvalContext, freq: str) -> tuple[int, Counter[int]]:
    """Non-missing pre-event periods and valid period-on-period changes per calendar month (gaps break changes)."""
    e = ctx.event
    info = ctx.info
    key = SeriesKey(e.source_dataset_ids[0], e.product_key, e.price_type)
    first = period_of(e.observation_start, freq)
    if len(e.enterprise_ids) == 1:
        series = load_entity_series(ctx.con, info, key, freq, e.enterprise_ids, None, e.observation_end).get(
            e.enterprise_ids[0]
        )
    else:
        series = load_market_series(ctx.con, info, key, freq, None, e.observation_end)
    if series is None:
        return 0, Counter()
    pre = [i for i, p in enumerate(series.periods) if p < first]
    changes = series.log_changes()
    months: Counter[int] = Counter()
    for i in pre:
        if math.isfinite(changes[i]):
            months[series.periods[i].month] += 1
    return len(pre), months


COLLINEAR_R = 0.8  # |r| of pre-event Δlog between two macro drivers above which their split is not identified
MIN_PAIRED_CHANGES = 8
MACRO_FACTORS = ("wholesale_price", "usd_uzs", "inflation", "fuel")
PERIOD_SQL = {
    "day": "obs_date",
    "week": "CAST(date_trunc('week', obs_date) AS DATE)",
    "month": "CAST(date_trunc('month', obs_date) AS DATE)",
}


def _driver_levels(ctx: EvalContext, name: str, factor: FactorOut, freq: str) -> dict[date, float]:
    """Period medians of a macro driver as the explanation read it (its source datasets, price type or factor id)."""
    sources = [s.strip() for s in str(factor.details.get("source") or "").split(",") if s.strip()]
    if not sources or freq not in PERIOD_SQL:
        return {}
    marks = ", ".join("?" for _ in sources)
    if name == "wholesale_price":
        price_type = factor.details.get("price_type")
        if not price_type:
            return {}
        rows = ctx.con.execute(
            f"SELECT {PERIOD_SQL[freq]} AS period, median(price_value) FROM obs.price_observations"
            f" WHERE dataset_id IN ({marks}) AND product_id = ? AND price_type = ? AND eligible AND price_value > 0"
            " GROUP BY 1",
            [*sources, ctx.event.product_id, price_type],
        ).fetchall()
    else:
        factor_id = factor.details.get("factor_id")
        if not factor_id:
            return {}
        rows = ctx.con.execute(
            f"SELECT {PERIOD_SQL[freq]} AS period, median(value) FROM obs.factor_observations"
            f" WHERE dataset_id IN ({marks}) AND factor_id = ? AND value > 0 GROUP BY 1",
            [*sources, factor_id],
        ).fetchall()
    return {r[0]: float(r[1]) for r in rows if r[1] is not None}


def _adjacent(a: date, b: date, freq: str) -> bool:
    if freq == "day":
        return (b - a).days <= 4  # the next trading day across a weekend or a one-day holiday
    if freq == "week":
        return (b - a).days == 7
    return (b.year * 12 + b.month) - (a.year * 12 + a.month) == 1


def _changes(levels: dict[date, float], freq: str, end: date) -> dict[date, float]:
    days = sorted(d for d in levels if d <= end)
    return {
        b: math.log(levels[b] / levels[a])
        for a, b in zip(days, days[1:], strict=False)
        if _adjacent(a, b, freq) and levels[a] > 0 and levels[b] > 0
    }


def _entangled(ctx: EvalContext, ex: Explanation, name: str, freq: str) -> list[tuple[str, float]]:
    """Macro drivers of the same model whose pre-event changes move together (|r| ≥ 0.8): the joint model splits
    their effect, but the data cannot tell the parts apart (scenario 10). Computed once per run."""
    cache_key = f"entangled:{freq}"
    if cache_key not in ctx.cache:
        end = ex.model_spec.get("training_end")
        training_end = date.fromisoformat(str(end)) if end else ctx.event.observation_start
        series: dict[str, tuple[str, dict[date, float]]] = {}
        for f in ex.out.factors:
            if f.factor in MACRO_FACTORS and f.contribution_log is not None:
                changes = _changes(_driver_levels(ctx, f.factor, f, freq), freq, training_end)
                if changes:
                    series[f.factor] = (str(f.details.get("label_uz", f.factor)), changes)
        pairs: dict[str, list[tuple[str, float]]] = {}
        names = sorted(series)
        for i, a in enumerate(names):
            for b in names[i + 1 :]:
                common = sorted(set(series[a][1]) & set(series[b][1]))
                if len(common) < MIN_PAIRED_CHANGES:
                    continue
                x = np.array([series[a][1][d] for d in common])
                y = np.array([series[b][1][d] for d in common])
                if x.std() == 0 or y.std() == 0:
                    continue
                r = float(np.corrcoef(x, y)[0, 1])
                if abs(r) >= COLLINEAR_R:
                    pairs.setdefault(a, []).append((series[b][0], r))
                    pairs.setdefault(b, []).append((series[a][0], r))
        ctx.cache[cache_key] = pairs
    return list(ctx.cache[cache_key].get(name, []))


def evaluate_factor(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    hid = version.hypothesis_id
    name = FACTOR_OF[hid]
    e = ctx.event
    reqs_ids = [
        r.requirement_id for r in [*version.required_observations, *version.minimum_data_requirements]
    ]
    if hid == "H03" and not _cpi_available(ctx):
        return insufficient(
            "Rasmiy iste’mol narxlari indeksi yuklanmagan: inflyatsiya baholanmaydi.",
            [
                requirement(
                    version, "H03.R1", False, "obs.factor_observations da cpi_* qatori yo‘q (as-of bo‘yicha)"
                ),
                requirement(version, "H03.R2", False, "mahsulotsiz indeks yoki og‘irliklar yo‘q"),
            ],
        )
    result = run_explanation(ctx)
    if isinstance(result, ApiError):
        reason = f"Narx izohi hisoblanmadi: {result.detail}"
        return insufficient(
            reason, [requirement(version, r, False, reason) for r in reqs_ids if r.endswith(("R1", "R2"))]
        )
    ex = result
    freq = str(ex.scope.get("freq"))
    model = _model_draft(ctx, ex)
    factor = _factor(ex, name)
    drafts = [model]
    datasets = {e.source_dataset_ids[0]}
    if factor is None or factor.evidence_state == "not_evaluated":
        reason = str(factor.details.get("reason")) if factor else "omil natijada yo‘q"
        return _not_estimable(ctx, version, reason, ex, drafts)
    driver = None
    if name in ("wholesale_price", "usd_uzs", "inflation"):
        driver = _driver_draft(ctx, name, factor)
        drafts.append(driver)
        datasets.update(s.strip() for s in str(factor.details.get("source") or "").split(",") if s.strip())
    if factor.contribution_log is None:
        reason = str(factor.details.get("reason") or "omil baholanmadi")
        return _not_estimable(ctx, version, reason, ex, drafts)

    reqs = _requirements(ctx, version, ex, factor, freq)
    if hid == "H01":
        low = _wholesale_coverage(ctx, factor, freq)
        if low:
            reqs = [r for r in reqs if r.requirement_id != "H01.R5"] + [
                requirement(
                    version,
                    "H01.R5",
                    False,
                    f"savdo kunlarining yarmidan kami kuzatilgan davrlar: {', '.join(low[:6])}"
                    + (" …" if len(low) > 6 else ""),
                )
            ]
            return insufficient(
                "Ulgurji omil davrlarining ba’zilari savdo kunlarining yarmidan kamida kuzatilgan: bunday davr "
                "yetishmayotgan hisoblanadi va to‘ldirilmaydi.",
                reqs,
                drafts=drafts,
                datasets_read=datasets,
            )
    if hid == "H05":
        need = 24 if freq == "month" else 104
        periods, months = _season_counts(ctx, freq)
        short_months = sorted(m for m in range(1, 13) if months.get(m, 0) < 2)
        if periods < need or short_months:
            detail = f"hodisagacha {periods} ta davr (kerak: {need})"
            if short_months:
                detail += f"; ikkitadan kam o‘zgarishli oylar: {', '.join(map(str, short_months))}"
            return insufficient(
                "Mavsumiylik uchun hodisagacha tarix yetarli emas: " + detail + ".",
                [
                    requirement(version, "H05.R1", periods >= need, detail),
                    requirement(version, "H05.R2", not short_months, detail),
                    requirement(version, "H05.R3", False, "ko‘chib yuruvchi bayramlar kalendari saqlanmagan"),
                ],
                drafts=drafts,
                datasets_read=datasets,
            )

    assessment, relationship, outcome = STATE[factor.evidence_state]
    key = f"factor:{name}:{model.key}"
    label = factor.details.get("label_uz", name)
    state_uz = (
        SPANS_ZERO_UZ
        if factor.evidence_state == "insufficient_evidence"
        else factor.details.get("state_uz", factor.evidence_state)
    )
    reason = f"{label}: {state_uz}."
    entangled = _entangled(ctx, ex, name, freq)
    unidentified: list[Spread] = []
    if entangled:
        others = ", ".join(f"{label} (r = {r:.2f})" for label, r in entangled)
        note = f"Hodisagacha bu omil {others} bilan birga harakatlangan: modeldagi hissalari ajratilmaydi."
        unidentified.append(
            Spread("unidentified_factor", "Omillar hissasi ajratilmaydi", note_uz=note, key=key)
        )
        reason = f"{reason} {note}"
        if assessment in ("SUPPORTING_EVIDENCE", "CONTRADICTING_EVIDENCE"):
            assessment, relationship, outcome = "INCONCLUSIVE", "UNRESOLVED", "inconclusive"
    if not ex.out.attribution_defensible:
        # The explanation withholds attribution when its drivers do not beat drift out of sample; then no reading of
        # a factor's share is defensible either, whatever its own interval says (directive 14, sections 12 and 13).
        assessment, relationship, outcome = "INCONCLUSIVE", "UNRESOLVED", "inconclusive"
        reason = f"{label}: {NO_ATTRIBUTION_UZ}."
    interval = factor.interval
    contribution = Draft(
        key=key,
        kind="model_estimate",
        data_class=estimate_class(ctx.data_class),
        title_uz=f"Omil hissasi: {factor.details.get('label_uz', name)}",
        values={
            "contribution_pct": factor.contribution_pct,
            "contribution_log": factor.contribution_log,
            "interval_low_log": interval.ci_low if interval else None,
            "interval_high_log": interval.ci_high if interval else None,
            "observed_change_pct": ex.out.observed_change_pct,
            "evidence_state": factor.evidence_state,
            "lag_profile": str(factor.details.get("lag_profile") or ""),
        },
        units={
            "contribution_pct": "%",
            "contribution_log": "log",
            "interval_low_log": "log",
            "interval_high_log": "log",
            "observed_change_pct": "%",
        },
        dataset_id=e.source_dataset_ids[0],
        period=model.period,
        method_id=version.method_id,
        method_version=version.method_version,
        model_version=ex.out.model_version,
        open_ref=model.open_ref,
        derived_from=[model.key, *([driver.key] if driver else [])],
    )
    drafts.append(contribution)
    explained = (
        abs(factor.contribution_log) / abs(math.log1p(ex.out.observed_change_pct / 100))
        if ex.out.observed_change_pct
        else None
    )
    test = Test(
        f"{hid}.contribution",
        f"Omil hissasi va 95 % oralig‘i: {factor.details.get('label_uz', name)}",
        version.method_id,
        version.method_version,
        outcome,
        {
            "contribution_pct": factor.contribution_pct,
            "share_of_move": None if explained is None else round(explained, 6),
            "lags": ex.model_spec.get("lags"),
            "driver_correlation": max((round(r, 6) for _, r in entangled), key=abs, default=None),
        },
        reason,
        [key],
    )
    metrics = [
        Metric("contribution_pct", "Omil hissasi", factor.contribution_pct, key, "%", interval),
        Metric(
            "observed_change_pct",
            "Kuzatilgan o‘zgarish (model oynasi)",
            ex.out.observed_change_pct,
            model.key,
            "%",
        ),
        Metric(
            "expected_change_pct",
            "Model kutgan o‘zgarish",
            ex.out.expected_change_pct,
            model.key,
            "%",
            ex.out.prediction_interval,
        ),
    ]
    spreads = [
        Spread(
            "parameter_interval",
            "Omil hissasining 95 % oralig‘i (log punkt)",
            interval.ci_low if interval else None,
            interval.ci_high if interval else None,
            0.95,
            "log",
            key=key,
        )
    ]
    if ex.out.prediction_interval is not None:
        spreads.append(
            Spread(
                "prediction_interval",
                "Kutilgan o‘zgarishning 95 % bashorat oralig‘i",
                ex.out.prediction_interval.ci_low,
                ex.out.prediction_interval.ci_high,
                0.95,
                "%",
                key=model.key,
            )
        )
    spreads.extend(unidentified)
    limitations = []
    if len(e.enterprise_ids) > 1:
        limitations.append("Bir nechta sotuvchili hodisa: izoh to‘plamdagi bozor (median) qatori uchun.")
    if hid == "H02":
        limitations.append(
            "Mahsulotning import ulushi noma’lum: kurs bilan bog‘liqlik import xarajatini isbotlamaydi."
        )
        limitations.append("Musbat va manfiy kurs shoklari asimmetriyasi bu usul versiyasida baholanmaydi.")
    if hid == "H05":
        limitations.append(
            "Ramazon va Qurbon hayiti ta’siri modellashtirilmagan (sanali kalendar saqlanmagan)."
        )
    return evaluated(
        assessment,
        reason,
        reqs,
        drafts=drafts,
        links=[Link(key, relationship)],
        tests=[test],
        metrics=metrics,
        uncertainty=spreads,
        model=_model_reference(ctx, ex),
        limitations_uz=limitations,
        datasets_read=datasets,
    )


def _requirements(
    ctx: EvalContext, version: HypothesisVersionOut, ex: Explanation, factor: FactorOut, freq: str
) -> list[DataRequirementState]:
    hid = version.hypothesis_id
    rows = ex.out.diagnostics.get("training_rows")
    found = f"o‘quv qatorlari: {rows}; chastota: {freq}; lag: {ex.model_spec.get('lags')}"
    states = []
    for spec in [*version.required_observations, *version.minimum_data_requirements]:
        rid = spec.requirement_id
        if spec.kind == "document" or rid == "H05.R3":
            states.append(requirement(version, rid, False, "joriy snapshotda yo‘q; so‘rov orqali"))
        elif hid == "H01" and rid == "H01.R3":
            states.append(
                requirement(
                    version,
                    rid,
                    True,
                    f"ulgurji narx turi: {factor.details.get('price_type')}; "
                    f"manba: {factor.details.get('source')}",
                )
            )
        else:
            states.append(requirement(version, rid, True, found))
    return states


def _not_estimable(
    ctx: EvalContext, version: HypothesisVersionOut, reason: str, ex: Explanation, drafts: list[Draft]
) -> Outcome:
    states = []
    for spec in [*version.required_observations, *version.minimum_data_requirements]:
        met = spec.kind != "document" and spec.requirement_id not in (
            "H01.R2",
            "H01.R3",
            "H01.R4",
            "H02.R1",
            "H02.R2",
            "H02.R3",
            "H05.R1",
            "H05.R2",
            "H05.R3",
        )
        states.append(requirement(version, spec.requirement_id, met, reason if not met else "kuzatilgan"))
    if version.hypothesis_id == "H01" and "chakana" in reason and "ulgurji omil" in reason:
        return Outcome(status="NOT_APPLICABLE", reason_uz=reason, requirements=states)
    return insufficient(
        f"Omil baholanmadi: {reason}.",
        states,
        drafts=drafts,
        model=_model_reference(ctx, ex),
        datasets_read={ctx.event.source_dataset_ids[0]},
    )
