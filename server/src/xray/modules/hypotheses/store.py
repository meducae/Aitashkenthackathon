"""Persistence of schema hyp: registry seeding, market events, runs with everything a run derived (evaluations,
evidence, relationships, request snapshots), and reading them back as contract models exactly as computed. Inserts
only; the one mutable row is an evidence request's review status, changed by the service with its history.

No access checks here: callers (service.py) check the case through investigations.api first."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, RowMapping, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert

from xray.contracts.hypotheses import (
    DatasetVersion,
    EvaluationReviewOut,
    EvidenceGraphNode,
    EvidenceItem,
    EvidenceRelationship,
    HypothesisEvaluation,
    HypothesisRunSummary,
    MarketEvent,
    NodeRef,
    SharedEvidence,
)
from xray.contracts.investigations import UserRef
from xray.db.schema import hyp, iam
from xray.modules.hypotheses import engine
from xray.modules.hypotheses.canonical import sha256_of
from xray.modules.hypotheses.engine import EngineResult
from xray.modules.hypotheses.events import NormalizedEvent, event_canonical
from xray.modules.hypotheses.registry import EVALUATION_ORDER, METHODOLOGY_VERSION, Registry

RETIRED_REASON = "registr faylida nofaol (retired) deb belgilangan"


class RegistryMismatch(RuntimeError):
    """The registry files and the stored or coded versions disagree: a deployment error, never a user error."""


# ------------------------------------------------------------------------------------------------------ registry


def seed_registry(conn: Connection, registry: Registry) -> None:
    """Insert missing definitions, versions and retirements (idempotent, safe under concurrency). A stored version
    whose content differs from the file, or an active version whose method the code does not implement at that
    version, is refused: versions are insert-only and a changed definition needs a new version."""
    mismatches = engine.method_mismatches(registry)
    if mismatches:
        raise RegistryMismatch("registry method versions differ from the code: " + "; ".join(mismatches))
    definitions = list(registry.definitions.values())
    conn.execute(
        pg_insert(hyp.hypothesis_definitions)
        .values([{"hypothesis_id": d.hypothesis_id, "family": d.family} for d in definitions])
        .on_conflict_do_nothing()
    )
    versions = [v for d in definitions for v in d.versions]
    conn.execute(
        pg_insert(hyp.hypothesis_versions)
        .values(
            [
                {
                    "hypothesis_id": v.hypothesis_id,
                    "version": v.version,
                    "methodology_version": v.methodology_version,
                    "method_id": v.method_id,
                    "method_version": v.method_version,
                    "definition": v.model_dump(mode="json", exclude={"created_at"}),
                    "content_sha256": v.content_sha256,
                }
                for v in versions
            ]
        )
        .on_conflict_do_nothing()
    )
    V = hyp.hypothesis_versions
    stored = {
        (r.hypothesis_id, r.version): r.content_sha256
        for r in conn.execute(select(V.c.hypothesis_id, V.c.version, V.c.content_sha256))
    }
    changed = sorted(
        f"{v.hypothesis_id} {v.version}"
        for v in versions
        if stored.get((v.hypothesis_id, v.version)) != v.content_sha256
    )
    if changed:
        raise RegistryMismatch("stored registry versions differ from the files: " + ", ".join(changed))
    retired = [
        {"hypothesis_id": v.hypothesis_id, "version": v.version, "reason": RETIRED_REASON}
        for v in versions
        if v.status == "retired"
    ]
    if retired:
        conn.execute(pg_insert(hyp.hypothesis_version_retirements).values(retired).on_conflict_do_nothing())


def stored_definitions(
    conn: Connection, pairs: Iterable[tuple[str, str]]
) -> dict[tuple[str, str], dict[str, Any]]:
    """The stored definitions of the given (hypothesis, version) pairs: what a run actually used."""
    keys = sorted(set(pairs))
    if not keys:
        return {}
    V = hyp.hypothesis_versions
    rows = conn.execute(
        select(V.c.hypothesis_id, V.c.version, V.c.definition).where(
            tuple_(V.c.hypothesis_id, V.c.version).in_(keys)
        )
    )
    return {(r.hypothesis_id, r.version): dict(r.definition) for r in rows}


# ------------------------------------------------------------------------------------------------------ users


def users(conn: Connection, ids: Iterable[UUID | None]) -> dict[UUID, UserRef]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    U = iam.users
    rows = conn.execute(select(U.c.id, U.c.username, U.c.display_name).where(U.c.id.in_(wanted)))
    return {r.id: UserRef(id=str(r.id), username=r.username, display_name=r.display_name) for r in rows}


# ------------------------------------------------------------------------------------------------------ events


def insert_event(
    conn: Connection, normalized: NormalizedEvent, *, origin: str, created_by: UUID, created_at: datetime
) -> MarketEvent:
    e = normalized.event
    event_id = UUID(e.event_id)
    conn.execute(
        hyp.market_events.insert().values(
            id=event_id,
            case_id=UUID(str(e.case_id)),
            event_type=e.event_type,
            origin=origin,
            mode=e.mode,
            data_class=e.data_origin.value,
            dataset_id=e.source_dataset_ids[0],
            product_key=e.product_key,
            price_type=e.price_type,
            observation_start=e.observation_start,
            observation_end=e.observation_end,
            snapshot_id=e.snapshot_id,
            observation_count=e.source_observation_count,
            observation_set_sha256=e.source_observation_set_sha256,
            available_from=normalized.available_from,
            event=e.model_dump(mode="json"),
            content_sha256=sha256_of(event_canonical(e)),
            created_by=created_by,
            created_at=created_at,
        )
    )
    conn.execute(
        hyp.market_event_observations.insert(),
        [
            {"event_id": event_id, "observation_id": oid, "dataset_id": e.source_dataset_ids[0]}
            for oid in normalized.observation_ids
        ],
    )
    return e


def event_row(conn: Connection, event_id: UUID) -> RowMapping | None:
    return (
        conn.execute(select(hyp.market_events).where(hyp.market_events.c.id == event_id)).mappings().first()
    )


def event_observation_ids(conn: Connection, event_id: UUID) -> list[str]:
    obs = hyp.market_event_observations
    return list(
        conn.execute(
            select(obs.c.observation_id).where(obs.c.event_id == event_id).order_by(obs.c.observation_id)
        ).scalars()
    )


def event_out(row: RowMapping) -> MarketEvent:
    return MarketEvent.model_validate(row["event"])


# ------------------------------------------------------------------------------------------------------ runs


@dataclass
class RunInput:
    """What a run was computed from, stored with it."""

    run_id: UUID
    case_id: UUID
    event_id: UUID
    parent_run_id: UUID | None
    trigger: str
    mode: str
    data_class: str
    snapshot_id: str
    as_of: date
    source_versions: list[DatasetVersion]
    record_ids: list[str]
    ownership_links: list[tuple[str, str, str]]
    inherited_from: dict[str, str]
    job_id: UUID | None
    created_by: UUID | None
    created_at: datetime
    reason: str | None


def links_sha256(links: list[tuple[str, str, str]]) -> str:
    return sha256_of([list(link) for link in sorted(links)])


def insert_run(conn: Connection, run: RunInput, result: EngineResult) -> None:
    """The run and everything it derived, in one transaction. Requests are created on first sight (one per case and
    request key, status proposed, with its first history entry); each run stores its own snapshot of them."""
    reasons = sorted(
        {
            *result.retrospective_reasons_uz,
            *(r for e in result.evaluations for r in e.retrospective_reasons_uz),
        }
    )
    conn.execute(
        hyp.hypothesis_runs.insert().values(
            id=run.run_id,
            case_id=run.case_id,
            event_id=run.event_id,
            parent_run_id=run.parent_run_id,
            trigger=run.trigger,
            mode=run.mode,
            data_class=run.data_class,
            snapshot_id=run.snapshot_id,
            as_of=run.as_of,
            retrospective=bool(reasons) or any(e.retrospective for e in result.evaluations),
            retrospective_reasons=reasons,
            source_files=[v.model_dump(mode="json") for v in run.source_versions],
            registry_versions=result.registry_versions,
            methodology_version=next(
                (e.methodology_version for e in result.evaluations), METHODOLOGY_VERSION
            ),
            code_version=engine.ENGINE_VERSION,
            method_versions=result.method_versions,
            analyst_record_ids=sorted(run.record_ids),
            inherited_from=run.inherited_from,
            status="partial" if result.partial else "succeeded",
            job_id=run.job_id,
            ownership_links=[list(link) for link in sorted(run.ownership_links)],
            ownership_links_sha256=links_sha256(run.ownership_links),
            graph={
                "nodes": [n.model_dump(mode="json") for n in result.nodes],
                "shared_evidence": [s.model_dump(mode="json") for s in result.shared],
            },
            reason=run.reason,
            created_by=run.created_by,
            created_at=run.created_at,
        )
    )
    conn.execute(
        hyp.hypothesis_evaluations.insert(),
        [
            {
                "id": e.evaluation_id,
                "run_id": run.run_id,
                "case_id": run.case_id,
                "event_id": run.event_id,
                "hypothesis_id": e.hypothesis_id,
                "hypothesis_version": e.hypothesis_version,
                "evaluation_status": e.evaluation_status,
                "evidence_assessment": e.evidence_assessment,
                "gated": bool(e.gated_by),
                "method_id": e.method_id,
                "method_version": e.method_version,
                "data_class": e.data_origin.value,
                "retrospective": e.retrospective,
                "result": e.model_dump(mode="json", exclude={"reviews"}),
                "result_sha256": e.result_sha256,
                "created_at": run.created_at,
            }
            for e in result.evaluations
        ],
    )
    if result.evidence:
        conn.execute(
            hyp.hypothesis_evidence.insert(),
            [
                {
                    "id": item.evidence_id,
                    "case_id": run.case_id,
                    "run_id": run.run_id,
                    "kind": item.kind,
                    "epistemic_type": item.epistemic_type,
                    "data_class": item.data_class.value,
                    "title": item.title_uz,
                    "body": item.model_dump(mode="json"),
                    "dataset_id": item.dataset_id,
                    "snapshot_id": run.snapshot_id,
                    "period_start": item.observation_period.start if item.observation_period else None,
                    "period_end": item.observation_period.end if item.observation_period else None,
                    "method_id": item.method_id,
                    "method_version": item.method_version,
                    "shared_key": item.shared_key,
                    "derived_from": list(item.derived_from),
                    "content_sha256": item.content_sha256,
                    "created_at": run.created_at,
                }
                for item in result.evidence
            ],
        )
    if result.relationships:
        conn.execute(
            hyp.evidence_relationships.insert(),
            [
                {
                    "id": r.relationship_id,
                    "run_id": run.run_id,
                    "source_type": r.source.node_type,
                    "source_id": r.source.node_id,
                    "target_type": r.target.node_type,
                    "target_id": r.target.node_id,
                    "relationship": r.relationship,
                    "hypothesis_id": r.hypothesis_id,
                    "note": r.note_uz,
                    "created_at": run.created_at,
                }
                for r in result.relationships
            ],
        )
    if result.requests:
        R = hyp.evidence_requests
        created = conn.execute(
            pg_insert(R)
            .values(
                [
                    {
                        "id": UUID(d.request_id),
                        "case_id": run.case_id,
                        "event_id": run.event_id,
                        "request_key": d.request_key,
                        "template_id": d.template.template_id,
                        "review_status": "proposed",
                        "created_at": run.created_at,
                        "updated_at": run.created_at,
                    }
                    for d in result.requests
                ]
            )
            .on_conflict_do_nothing()
            .returning(R.c.id)
        ).scalars()
        new = sorted(created)
        if new:
            conn.execute(
                hyp.evidence_request_events.insert(),
                [
                    {
                        "request_id": rid,
                        "at": run.created_at,
                        "actor_id": run.created_by,
                        "from_status": None,
                        "to_status": "proposed",
                        "note": None,
                        "run_id": run.run_id,
                    }
                    for rid in new
                ],
            )
        conn.execute(
            hyp.evidence_request_snapshots.insert(),
            [
                {
                    "request_id": UUID(d.request_id),
                    "run_id": run.run_id,
                    "priority_rank": d.priority_rank,
                    "priority_reason": d.priority_reason_uz,
                    "priority_components": d.priority_components,
                    "current_availability": d.availability,
                    "body": request_body(d),
                    "created_at": run.created_at,
                }
                for d in result.requests
            ],
        )


def request_body(d: Any) -> dict[str, Any]:
    """The request as the run derived it (everything but its review status and history)."""
    t = d.template
    return {
        "request_key": d.request_key,
        "template_id": t.template_id,
        "requested_evidence_uz": t.requested_evidence_uz,
        "reason_uz": t.reason_uz,
        "hypothesis_ids": list(d.hypothesis_ids),
        "requirement_id": t.requirement_id,
        "test_id": None,  # templates name a requirement; no single test derives a request
        "expected_value_uz": t.expected_value_uz,
        "distinguishes": list(t.distinguishes),
        "required_period": d.required_period.model_dump(mode="json"),
        "required_product_specification": d.required_product_specification,
        "relevant_enterprise_ids": list(d.relevant_enterprise_ids),
    }


# ------------------------------------------------------------------------------------------------------ reading runs


def run_row(conn: Connection, run_id: UUID) -> RowMapping | None:
    return (
        conn.execute(select(hyp.hypothesis_runs).where(hyp.hypothesis_runs.c.id == run_id)).mappings().first()
    )


def latest_run_row(conn: Connection, event_id: UUID) -> RowMapping | None:
    H = hyp.hypothesis_runs
    return (
        conn.execute(
            select(H).where(H.c.event_id == event_id).order_by(H.c.created_at.desc(), H.c.id.desc()).limit(1)
        )
        .mappings()
        .first()
    )


def run_summary(
    row: RowMapping, people: dict[UUID, UserRef], stale_reasons: list[str], *, demo: bool = False
) -> HypothesisRunSummary:
    return HypothesisRunSummary(
        run_id=str(row["id"]),
        case_id=str(row["case_id"]),
        event_id=str(row["event_id"]),
        parent_run_id=str(row["parent_run_id"]) if row["parent_run_id"] else None,
        trigger=row["trigger"],
        mode=row["mode"],
        demo=demo,
        snapshot_id=row["snapshot_id"],
        as_of=row["as_of"],
        retrospective=row["retrospective"],
        retrospective_reasons_uz=list(row["retrospective_reasons"]),
        source_dataset_versions=[DatasetVersion.model_validate(v) for v in row["source_files"]],
        registry_versions=dict(row["registry_versions"]),
        methodology_version=row["methodology_version"],
        code_version=row["code_version"],
        method_versions=dict(row["method_versions"]),
        analyst_evidence_ids=list(row["analyst_record_ids"]),
        inherited_from=dict(row["inherited_from"]),
        status=row["status"],
        stale=bool(stale_reasons),
        stale_reasons_uz=stale_reasons,
        created_by=people.get(row["created_by"]) if row["created_by"] else None,
        created_at=row["created_at"],
    )


def reviews_for(conn: Connection, evaluation_ids: list[str]) -> dict[str, list[EvaluationReviewOut]]:
    if not evaluation_ids:
        return {}
    R = hyp.hypothesis_reviews
    rows = list(
        conn.execute(
            select(R).where(R.c.evaluation_id.in_(evaluation_ids)).order_by(R.c.created_at, R.c.id)
        ).mappings()
    )
    people = users(conn, (r["created_by"] for r in rows))
    out: dict[str, list[EvaluationReviewOut]] = {}
    for r in rows:
        out.setdefault(r["evaluation_id"], []).append(
            EvaluationReviewOut(
                id=str(r["id"]),
                kind=r["kind"],
                note=r["note"],
                created_by=people[r["created_by"]],
                created_at=r["created_at"],
            )
        )
    return out


def evaluation_out(row: RowMapping, reviews: dict[str, list[EvaluationReviewOut]]) -> HypothesisEvaluation:
    return HypothesisEvaluation.model_validate({**row["result"], "reviews": reviews.get(row["id"], [])})


def evaluations_of(conn: Connection, run_id: UUID) -> list[HypothesisEvaluation]:
    E = hyp.hypothesis_evaluations
    rows = list(conn.execute(select(E).where(E.c.run_id == run_id)).mappings())
    reviews = reviews_for(conn, [r["id"] for r in rows])
    order = {h: i for i, h in enumerate(EVALUATION_ORDER)}
    return sorted(
        (evaluation_out(r, reviews) for r in rows), key=lambda e: order.get(e.hypothesis_id, len(order))
    )


def evaluation_row(conn: Connection, evaluation_id: str) -> RowMapping | None:
    E = hyp.hypothesis_evaluations
    return conn.execute(select(E).where(E.c.id == evaluation_id)).mappings().first()


def evidence_of(conn: Connection, run_id: UUID) -> list[EvidenceItem]:
    V = hyp.hypothesis_evidence
    rows = conn.execute(select(V.c.body).where(V.c.run_id == run_id).order_by(V.c.id)).scalars()
    return [EvidenceItem.model_validate(b) for b in rows]


def relationships_of(conn: Connection, run_id: UUID) -> list[EvidenceRelationship]:
    R = hyp.evidence_relationships
    rows = conn.execute(select(R).where(R.c.run_id == run_id).order_by(R.c.id)).mappings()
    return [
        EvidenceRelationship(
            relationship_id=r["id"],
            run_id=str(run_id),
            source=NodeRef(node_type=r["source_type"], node_id=r["source_id"]),
            target=NodeRef(node_type=r["target_type"], node_id=r["target_id"]),
            relationship=r["relationship"],
            hypothesis_id=r["hypothesis_id"],
            note_uz=r["note"],
        )
        for r in rows
    ]


def graph_of(row: RowMapping) -> tuple[list[EvidenceGraphNode], list[SharedEvidence]]:
    graph = row["graph"]
    return (
        [EvidenceGraphNode.model_validate(n) for n in graph["nodes"]],
        [SharedEvidence.model_validate(s) for s in graph["shared_evidence"]],
    )
