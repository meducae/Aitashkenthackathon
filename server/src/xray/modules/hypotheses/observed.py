"""Workspace region 2: the event's observed series (with context before the baseline), its markers, and what the
run's price explanation expected: the event-level movement and the per-period path the engine published
(ExplanationOut.path). Read only. Every point is an observation or a value the engine computed; nothing is
interpolated, and the expected side is empty with its reason when the run has no explanation.

For PriceChart's primitives (directive 11) it also returns the residuals, the dated regions and the data-quality
markers, and states its source, period and cut. A replay frame shows the recorded observations dated on or before
it, as surveillance's replay does (a day's stored observation is in that day's frame), with the event's run of the
latest as-of on or before the frame, so the run never read past it."""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date, timedelta
from math import exp
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Connection, RowMapping, select

from xray.contracts.dna import Uncertainty
from xray.contracts.hypotheses import (
    ChartRegion,
    DateRange,
    EventMarker,
    EvidenceGraph,
    EvidenceItem,
    ExpectedMovement,
    ExpectedPathPoint,
    FactorClass,
    FactorPoint,
    MarketEvent,
    ModelReference,
    ObservedExpected,
    QualityFindingRef,
    QualityMarker,
    ResidualPoint,
    SeriesPoint,
)
from xray.core.errors import UnprocessableData
from xray.core.schemas import Provenance
from xray.db.schema import ana, hyp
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
NOT_EVALUATED_AT_FRAME_UZ = "Bu kadrgacha voqea baholanmagan: kutilgan harakat yo‘q."
QUALITY_MARKER_CAP = (
    500  # markers returned: excluded first, then limited, then reviewed; the total counts all
)
EXCLUDED_LABELS_UZ = {"quarantined": "Karantinda", "rejected": "Rad etilgan"}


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


def _window_start(event: MarketEvent) -> date:
    return event.baseline_period.start - timedelta(
        days=CONTEXT_PERIODS * PERIOD_DAYS[event.observation_frequency]
    )


@dataclass(frozen=True)
class Cut:
    """What a read shows. Without a frame: what was available by as_of (the run's as-of, else the event's
    available_from). With a replay frame: the observations dated on or before it."""

    as_of: date
    frame: date | None = None

    def sql(self) -> tuple[str, date]:
        if self.frame is None:
            return f"{available_from_sql('p.obs_date', 'p.freq', 'lag')} <= ?", self.as_of
        return "p.obs_date <= ?", self.frame


def _window(con: Any, event: MarketEvent, cut: Cut) -> tuple[str, list[Any]]:
    """The shown window's observations of the event's series (every state), within the cut: SQL and params."""
    start = _window_start(event)
    entity_sql, params = "", [event.source_dataset_ids[0], event.product_key, event.price_type, start]
    params.append(event.observation_end)
    if event.enterprise_ids:
        entity_sql = f" AND p.entity_id IN ({', '.join('?' for _ in event.enterprise_ids)})"
        params.extend(event.enterprise_ids)
    condition, value = cut.sql()
    params.append(value)
    sql = (
        "SELECT p.observation_id, p.obs_date, p.entity_id, p.price, p.reliability_state, p.eligible"
        f" FROM obs.price_observations p{_publication_join(con)}"
        " WHERE p.dataset_id = ? AND p.product_key = ? AND p.price_type = ?"
        f" AND p.obs_date >= ? AND p.obs_date <= ?{entity_sql} AND {condition}"
    )
    return sql, params


def _observed(con: Any, event: MarketEvent, cut: Cut) -> list[SeriesPoint]:
    """The event's series from CONTEXT_PERIODS before its baseline to its end, within the cut. One
    enterprise: each observation with its id; several (or the market): the median per date, a computed point.
    Eligible observations only: what data quality excluded is a marker, never a point."""
    window, params = _window(con, event, cut)
    rows = con.execute(
        f"SELECT * FROM ({window}) w WHERE w.eligible ORDER BY w.obs_date, w.entity_id, w.observation_id",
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
    con: Any, explanation: RowMapping, classes: dict[str, str], event: MarketEvent, start: date, cut: Cut
) -> list[FactorPoint]:
    """The macro drivers the explanation read (input_datasets with a factor_id), over the shown window."""
    out: list[FactorPoint] = []
    condition, value = cut.sql()
    for item in explanation["input_datasets"]:
        factor_id, role = item.get("factor_id"), item.get("role")
        if not factor_id or not role:
            continue
        rows = con.execute(
            "SELECT p.obs_date, p.value, p.unit, p.dataset_id, p.data_class FROM obs.factor_observations p"
            f"{_publication_join(con)} WHERE p.dataset_id = ? AND p.factor_id = ? AND p.obs_date >= ?"
            f" AND p.obs_date <= ? AND {condition} ORDER BY p.obs_date",
            [item["dataset_id"], factor_id, start, event.observation_end, value],
        ).fetchall()
        out += [
            FactorPoint(
                date=r[0],
                factor=str(role),
                label_uz=LABELS.get(str(role), str(role)),
                factor_class=cast(FactorClass, classes.get(str(role), "external")),
                value=float(r[1]),
                unit=str(r[2]),
                dataset_id=str(r[3]),
                data_class=Provenance(str(r[4])),
            )
            for r in rows
        ]
    return out


def _quality_label(state: str, excluded: bool, findings: list[QualityFindingRef]) -> str:
    title = next((f.title_uz for f in findings if f.title_uz), None) or (
        findings[0].rule_id if findings else None
    )
    if excluded:
        head = EXCLUDED_LABELS_UZ.get(state, "Tahlildan chiqarilgan")
    elif state == "accepted_with_limitations":
        head = "Cheklov bilan qabul qilingan"
    elif any(f.decision for f in findings):
        head = "Ko‘rib chiqilib qabul qilingan"
    else:
        head = "Sifat belgisi"
    return f"{head}: {title}" if title else head


def _quality(con: Any, event: MarketEvent, cut: Cut) -> tuple[list[QualityMarker], int]:
    """Observations in the shown window that data quality excluded (not eligible), limited (accepted with
    limitations) or flagged (a finding, reviewed or not), with their findings and the reviewer's decisions."""
    window, params = _window(con, event, cut)
    if _has(con, "meta", "quality_findings") and _has(con, "meta", "quality_rules"):
        # A finding names the observation or the record behind it: a registry deal's observations are
        # '<deal_id>:<price_type>' (warehouse/build/registry.py). Both keys are matched, each as an equi-join.
        dataset = event.source_dataset_ids[0]
        sql = (
            f"WITH w AS ({window}), f AS ("
            " SELECT record_id AS obs_key, rule_id, dataset_id, decision, resulting_state FROM meta.quality_findings"
            " WHERE dataset_id = ? UNION ALL"
            " SELECT record_id || ':' || ?, rule_id, dataset_id, decision, resulting_state FROM meta.quality_findings"
            " WHERE dataset_id = ?)"
            " SELECT w.observation_id, w.obs_date, w.entity_id, w.reliability_state, w.eligible,"
            " f.rule_id, r.title, r.classification, f.decision, f.resulting_state"
            " FROM w LEFT JOIN f ON f.obs_key = w.observation_id"
            " LEFT JOIN meta.quality_rules r ON r.rule_id = f.rule_id AND r.dataset_id = f.dataset_id"
            " WHERE NOT w.eligible OR w.reliability_state <> 'accepted' OR f.rule_id IS NOT NULL"
            " ORDER BY w.obs_date, w.entity_id, w.observation_id, f.rule_id"
        )
        params = [*params, dataset, event.price_type, dataset]
    else:  # a snapshot without the quality tables: the states alone
        sql = (
            "SELECT w.observation_id, w.obs_date, w.entity_id, w.reliability_state, w.eligible,"
            f" NULL, NULL, NULL, NULL, NULL FROM ({window}) w"
            " WHERE NOT w.eligible OR w.reliability_state <> 'accepted'"
            " ORDER BY w.obs_date, w.entity_id, w.observation_id"
        )
    found: dict[str, tuple[Any, list[QualityFindingRef]]] = {}
    for r in con.execute(sql, params).fetchall():
        _, findings = found.setdefault(str(r[0]), (r, []))
        if r[5] is not None:
            findings.append(
                QualityFindingRef(
                    rule_id=str(r[5]),
                    title_uz=r[6],
                    classification=r[7],
                    decision=r[8],
                    resulting_state=str(r[9]),
                )
            )
    markers = [
        QualityMarker(
            date=r[1],
            observation_id=oid,
            entity_id=str(r[2]),
            reliability_state=str(r[3]),
            excluded=not r[4],
            label_uz=_quality_label(str(r[3]), not r[4], findings),
            findings=findings,
        )
        for oid, (r, findings) in found.items()
    ]

    def weight(m: QualityMarker) -> int:
        return 0 if m.excluded else 1 if m.reliability_state != "accepted" else 2

    kept = sorted(markers, key=lambda m: (weight(m), m.date, m.entity_id, m.observation_id))[
        :QUALITY_MARKER_CAP
    ]
    return sorted(kept, key=lambda m: (m.date, m.entity_id, m.observation_id)), len(markers)


def _regions(event: MarketEvent, graph: EvidenceGraph | None) -> list[ChartRegion]:
    """The baseline and event windows, then a region per other evidence period (see ChartRegion)."""
    base = event.baseline_period
    on_base: list[EvidenceItem] = []
    on_event: list[EvidenceItem] = []
    other: dict[tuple[date, date, Provenance], list[EvidenceItem]] = {}
    for item in graph.evidence if graph is not None else []:
        period = item.observation_period
        if item.kind == "source_observations" or period is None:
            continue
        span = (period.start, period.end)
        if span == (base.start, base.end):
            on_base.append(item)
        elif span in ((event.observation_start, event.observation_end), (base.start, event.observation_end)):
            on_event.append(item)
        else:
            other.setdefault((period.start, period.end, item.data_class), []).append(item)

    def ids(items: list[EvidenceItem]) -> list[str]:
        return sorted(i.evidence_id for i in items)

    def used(items: list[EvidenceItem]) -> list[str]:
        return sorted({h for i in items for h in i.used_by})

    regions = [
        ChartRegion(
            start=base.start,
            end=base.end,
            kind="baseline",
            label_uz="Bazaviy davr",
            evidence_ids=ids(on_base),
            used_by=used(on_base),
            data_class=event.data_origin,
        ),
        ChartRegion(
            start=event.observation_start,
            end=event.observation_end,
            kind="event",
            label_uz="Hodisa oynasi",
            evidence_ids=ids(on_event),
            used_by=used(on_event),
            data_class=event.data_origin,
            source=event.source,
        ),
    ]
    for (start, end, data_class), group in sorted(
        other.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2].value)
    ):
        items = sorted(group, key=lambda i: (i.title_uz, i.evidence_id))
        more = f" va yana {len(items) - 1} ta dalil" if len(items) > 1 else ""
        regions.append(
            ChartRegion(
                start=start,
                end=end,
                kind="evidence",
                label_uz=f"{items[0].title_uz}{more}",
                evidence_ids=ids(items),
                used_by=used(items),
                data_class=data_class,
            )
        )
    return regions


def _residuals(path: list[ExpectedPathPoint]) -> list[ResidualPoint]:
    """Observed against expected per published period, in percent of the expected price (see ResidualPoint)."""
    return [
        ResidualPoint(
            date=p.date,
            residual_pct=100 * (p.observed / p.expected - 1),
            band_low_pct=100 * (p.expected_low / p.expected - 1),
            band_high_pct=100 * (p.expected_high / p.expected - 1),
        )
        for p in path
        if p.observed is not None and p.expected > 0
    ]


def _run_as_of(conn: Connection, event_id: UUID, frame: date) -> RowMapping | None:
    """The event's run closest to the frame that does not read past it: the latest as-of on or before the frame, and
    the latest run among those that share it."""
    H = hyp.hypothesis_runs
    return (
        conn.execute(
            select(H)
            .where(H.c.event_id == event_id, H.c.as_of <= frame)
            .order_by(H.c.as_of.desc(), H.c.created_at.desc(), H.c.id.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )


def observed_expected(
    conn: Connection,
    actor: Actor,
    case_id: UUID,
    event_id: str,
    run_id: str | None,
    frame: date | None = None,
) -> ObservedExpected:
    api.require_case(conn, actor, case_id, "read")
    ev, run = service._resolve(conn, case_id, event_id, run_id)  # the run, if named, must be this event's
    assert ev is not None
    if frame is not None and run_id is None:
        run = _run_as_of(conn, ev["id"], frame)
    elif frame is not None and run is not None and run["as_of"] > frame:
        raise UnprocessableData(
            f"Bu baholash {run['as_of']} gacha ma’lum bo‘lgan ma’lumotni o‘qigan: {frame} kadrida ko‘rsatilmaydi.",
            code="invalid_frame",
            extra={"run_as_of": run["as_of"].isoformat()},
        )
    event = store.event_out(ev)
    snapshot_id = run["snapshot_id"] if run is not None else ev["snapshot_id"]
    run_as_of: date = run["as_of"] if run is not None else ev["available_from"]
    cut = Cut(as_of=run_as_of, frame=frame)
    markers = [
        EventMarker(date=event.baseline_period.start, kind="baseline", label_uz="Bazaviy kuzatuv"),
        EventMarker(date=event.observation_start, kind="start", label_uz="Hodisa boshi"),
        EventMarker(date=event.observation_end, kind="end", label_uz="Hodisa oxiri"),
    ]
    if run is not None:
        markers.append(EventMarker(date=run_as_of, kind="as_of", label_uz="Baholash sanasi (as-of)"))
    not_evaluated = NOT_EVALUATED_AT_FRAME_UZ if frame is not None else NOT_EVALUATED_UZ
    explanation, model, reason = _explanation(conn, run) if run is not None else (None, None, not_evaluated)
    classes = _factor_classes(conn, explanation["id"]) if explanation is not None else {}
    con = open_snapshot(snapshot_id, service._snapshot_path(conn, snapshot_id))
    try:
        observed = _observed(con, event, cut)
        start = observed[0].date if observed else event.baseline_period.start
        factors = _factors(con, explanation, classes, event, start, cut) if explanation is not None else []
        quality, quality_total = _quality(con, event, cut)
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
        dataset_id=event.source_dataset_ids[0],
        period=DateRange(start=_window_start(event), end=event.observation_end),
        as_of=run_as_of,
        frame=frame,
        residual_path=_residuals(path),
        regions=_regions(event, service._graph(run, conn) if run is not None else None),
        quality_markers=quality,
        quality_markers_total=quality_total,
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
