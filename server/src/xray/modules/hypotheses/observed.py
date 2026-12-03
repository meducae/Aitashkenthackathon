"""Workspace region 2: the event's observed series (with context before the baseline), its markers, and what the
run's price explanation expected: the event-level movement and the per-period path the engine published
(ExplanationOut.path). Read only. Every point is an observation or a value the engine computed; nothing is
interpolated, and the expected side is empty with its reason when the run has no explanation."""

from __future__ import annotations

import statistics
from datetime import date, timedelta
from math import exp
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, RowMapping, select

from xray.contracts.dna import Uncertainty
from xray.contracts.hypotheses import (
    EventMarker,
    ExpectedMovement,
    ExpectedPathPoint,
    FactorPoint,
    MarketEvent,
    ModelReference,
    ObservedExpected,
    SeriesPoint,
)
from xray.core.schemas import Provenance
from xray.db.schema import ana
from xray.modules.explanation.engine import LABELS
from xray.modules.hypotheses import service, store
from xray.modules.investigations import api
from xray.modules.investigations.api import Actor
from xray.warehouse.access import open_snapshot
from xray.warehouse.asof import available_from_sql

CONTEXT_PERIODS = 12  # observed periods shown before the baseline: context only, never part of the event set
PERIOD_DAYS = {"day": 1, "week": 7, "month": 31}
NOT_EVALUATED_UZ = "Bu voqea hali baholanmagan: kutilgan harakat baholashdan keyin ko‘rinadi."
FACTOR_HYPOTHESES = ("H01", "H02", "H03", "H05")  # the ones that run the price explanation
NO_FACTORS_UZ = "Bu hisobda omil gipotezalari (H01, H02, H03, H05) baholanmagan: kutilgan harakat yo‘q."
NO_EXPLANATION_UZ = "Omil gipotezalari baholandi, lekin narx izohlash modeli natija bermadi."
NO_DECOMPOSITION_UZ = (
    "Narx izohi modeli bu hodisa uchun yaroqli kutilgan harakat bermadi (dekompozitsiya yo‘q)."
)


def _has(con: Any, schema: str, table: str) -> bool:
    return bool(
        con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = ?",
            [schema, table],
        ).fetchone()[0]
    )


def _publication_join(con: Any) -> str:
    """meta.dataset_publication when the snapshot has it; otherwise an empty stand-in, so every lag reads unknown."""
    if _has(con, "meta", "dataset_publication"):
        return " LEFT JOIN meta.dataset_publication lag ON lag.dataset_id = p.dataset_id"
    return (
        " LEFT JOIN (SELECT NULL::VARCHAR AS dataset_id, NULL::INTEGER AS publication_lag_days,"
        " NULL::VARCHAR AS lag_kind) lag ON lag.dataset_id = p.dataset_id"
    )


def _observed(con: Any, event: MarketEvent, as_of: date) -> list[SeriesPoint]:
    """The event's series from CONTEXT_PERIODS before its baseline to its end, as available by as_of. One
    enterprise: each observation with its id; several (or the market): the median per date, a computed point."""
    start = event.baseline_period.start - timedelta(
        days=CONTEXT_PERIODS * PERIOD_DAYS[event.observation_frequency]
    )
    entity_sql, params = "", [event.source_dataset_ids[0], event.product_key, event.price_type, start]
    params.append(event.observation_end)
    if event.enterprise_ids:
        entity_sql = f" AND p.entity_id IN ({', '.join('?' for _ in event.enterprise_ids)})"
        params.extend(event.enterprise_ids)
    params.append(as_of)
    rows = con.execute(
        "SELECT p.observation_id, p.obs_date, p.entity_id, p.price FROM obs.price_observations p"
        f"{_publication_join(con)} WHERE p.dataset_id = ? AND p.product_key = ? AND p.price_type = ? AND p.eligible"
        f" AND p.obs_date >= ? AND p.obs_date <= ?{entity_sql}"
        f" AND {available_from_sql('p.obs_date', 'p.freq', 'lag')} <= ?"
        " ORDER BY p.obs_date, p.entity_id, p.observation_id",
        params,
    ).fetchall()
    if len({r[2] for r in rows}) == 1:
        return [SeriesPoint(date=r[1], value=float(r[3]), observation_id=str(r[0])) for r in rows]
    by_date: dict[date, list[float]] = {}
    for r in rows:
        by_date.setdefault(r[1], []).append(float(r[3]))
    # A median point is computed (observation_id None); its observations stay traceable through the event set.
    return [
        SeriesPoint(date=d, value=statistics.median(v), observation_id=None)
        for d, v in sorted(by_date.items())
    ]


def _explanation(conn: Connection, run: RowMapping) -> tuple[RowMapping | None, ModelReference | None, str]:
    """The run's stored price explanation (via its evaluations' model reference, inherited ones included, as the
    matrix shows them), or the reason there is none."""
    reason = NO_FACTORS_UZ
    for evaluation in service._matrix_evaluations(conn, run):
        model = evaluation.model_reference
        if model is not None and model.kind == "price_explanation" and model.id:
            try:
                key = UUID(model.id)
            except ValueError:
                continue
            row = (
                conn.execute(select(ana.explanation_runs).where(ana.explanation_runs.c.id == key))
                .mappings()
                .first()
            )
            if row is not None:
                return row, model, ""
        if evaluation.hypothesis_id in FACTOR_HYPOTHESES:
            reason = evaluation.status_reason_uz or NO_EXPLANATION_UZ
    return None, None, reason


def _factor_classes(conn: Connection, explanation_id: UUID) -> dict[str, str]:
    F = ana.explanation_factors
    return {
        str(r.factor): str(r.factor_class)
        for r in conn.execute(select(F.c.factor, F.c.factor_class).where(F.c.run_id == explanation_id))
    }


def _factors(
    con: Any, explanation: RowMapping, classes: dict[str, str], event: MarketEvent, start: date, as_of: date
) -> list[FactorPoint]:
    """The macro drivers the explanation read (input_datasets with a factor_id), over the shown window."""
    out: list[FactorPoint] = []
    for item in explanation["input_datasets"]:
        factor_id, role = item.get("factor_id"), item.get("role")
        if not factor_id or not role:
            continue
        rows = con.execute(
            "SELECT p.obs_date, p.value, p.unit, p.dataset_id, p.data_class FROM obs.factor_observations p"
            f"{_publication_join(con)} WHERE p.dataset_id = ? AND p.factor_id = ? AND p.obs_date >= ?"
            f" AND p.obs_date <= ? AND {available_from_sql('p.obs_date', 'p.freq', 'lag')} <= ? ORDER BY p.obs_date",
            [item["dataset_id"], factor_id, start, event.observation_end, as_of],
        ).fetchall()
        out += [
            FactorPoint(
                date=r[0],
                factor=str(role),
                label_uz=LABELS.get(str(role), str(role)),
                factor_class=classes.get(str(role), "external"),  # type: ignore[arg-type]
                value=float(r[1]),
                unit=str(r[2]),
                dataset_id=str(r[3]),
                data_class=Provenance(str(r[4])),
            )
            for r in rows
        ]
    return out


def observed_expected(
    conn: Connection, actor: Actor, case_id: UUID, event_id: str, run_id: str | None
) -> ObservedExpected:
    api.require_case(conn, actor, case_id, "read")
    ev, run = service._resolve(conn, case_id, event_id, run_id)  # the run, if named, must be this event's
    assert ev is not None
    event = store.event_out(ev)
    snapshot_id = run["snapshot_id"] if run is not None else ev["snapshot_id"]
    as_of: date = run["as_of"] if run is not None else ev["available_from"]
    markers = [
        EventMarker(date=event.baseline_period.start, kind="baseline", label_uz="Bazaviy kuzatuv"),
        EventMarker(date=event.observation_start, kind="start", label_uz="Hodisa boshi"),
        EventMarker(date=event.observation_end, kind="end", label_uz="Hodisa oxiri"),
    ]
    if run is not None:
        markers.append(EventMarker(date=as_of, kind="as_of", label_uz="Baholash sanasi (as-of)"))
    explanation, model, reason = (
        _explanation(conn, run) if run is not None else (None, None, NOT_EVALUATED_UZ)
    )
    classes = _factor_classes(conn, explanation["id"]) if explanation is not None else {}
    con = open_snapshot(snapshot_id, service._snapshot_path(conn, snapshot_id))
    try:
        observed = _observed(con, event, as_of)
        start = observed[0].date if observed else event.baseline_period.start
        factors = _factors(con, explanation, classes, event, start, as_of) if explanation is not None else []
    finally:
        con.close()
    expected: ExpectedMovement | None = None
    path: list[ExpectedPathPoint] = []
    if explanation is not None and model is not None:
        expected, path = _expected(explanation, model)
    return ObservedExpected(
        case_id=str(case_id),
        event_id=str(ev["id"]),
        run_id=str(run["id"]) if run is not None else None,
        price_type=event.price_type,
        unit=event.price_unit_label,
        freq=event.observation_frequency,
        data_class=event.data_origin,
        observed=observed,
        event_markers=markers,
        expected=expected,
        expected_unavailable_reason_uz=None
        if expected is not None
        else (NO_DECOMPOSITION_UZ if explanation is not None else (reason or NOT_EVALUATED_UZ)),
        expected_path=path,
        factor_timeline=factors,
    )


def _expected(
    explanation: RowMapping, model: ModelReference
) -> tuple[ExpectedMovement | None, list[ExpectedPathPoint]]:
    results = dict(explanation["results"])
    diagnostics = dict(results.get("diagnostics") or {})
    interval = results.get("prediction_interval")
    needed = ("expected_change_pct", "observed_change_pct", "residual_change_pct")
    if interval is None or any(results.get(k) is None for k in needed):
        return None, []
    movement = ExpectedMovement(
        base_date=date.fromisoformat(str(diagnostics.get("base_period") or results["event_start"])),
        end_date=date.fromisoformat(str(diagnostics.get("end_period") or results["event_end"])),
        observed_change_pct=float(results["observed_change_pct"]),
        expected_change_pct=float(results["expected_change_pct"]),
        interval=Uncertainty.model_validate(interval),
        residual_change_pct=float(results["residual_change_pct"]),
        residual_z=None if diagnostics.get("residual_z") is None else float(diagnostics["residual_z"]),
        model=model,
    )
    base = results.get("base_price")
    path: list[ExpectedPathPoint] = []
    if base is not None:
        for step in results.get("path") or []:
            logs = [step.get(k) for k in ("expected_log", "expected_low_log", "expected_high_log")]
            if any(v is None for v in logs):
                continue  # no valid decomposition for this period: nothing to draw, nothing filled
            observed_log = step.get("observed_log")
            path.append(
                ExpectedPathPoint(
                    date=date.fromisoformat(str(step["period"])),
                    observed=None if observed_log is None else float(base) * exp(float(observed_log)),
                    expected=float(base) * exp(float(step["expected_log"])),
                    expected_low=float(base) * exp(float(step["expected_low_log"])),
                    expected_high=float(base) * exp(float(step["expected_high_log"])),
                    n_obs=int(step["n_obs"]),
                )
            )
    return movement, path
