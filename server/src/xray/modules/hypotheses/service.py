"""Hypotheses use cases: market events on a case, evaluation runs (synchronous or the `hypotheses.evaluate` job),
recalculation, the matrix, history, evidence graph and requests, analyst records and reviews.

Every case access goes through investigations.api (the single writer of inv.*): reads need case read rights, writes
need cases.edit and edit rights on an open case. Runs are inserted on completion and never changed; an earlier run and
its evidence stay as they were. Assessments are never changed by a review."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import Connection, RowMapping, and_, exists, func, or_, select, text

from xray.contracts.hypotheses import (
    AnalystEvidenceCreate,
    AnalystEvidenceOut,
    AnalystEvidenceWithdraw,
    AnalystRecord,
    AnalyticalAction,
    DatasetVersion,
    EvaluateRequest,
    EvaluationReview,
    EventOriginRef,
    EventSourceFile,
    EvidenceGraph,
    EvidenceRequest,
    EvidenceRequestReview,
    HypothesisDefinitionOut,
    HypothesisEvaluation,
    HypothesisMatrix,
    HypothesisMatrixRow,
    HypothesisReport,
    HypothesisRunOut,
    HypothesisRunSummary,
    MarketEvent,
    MarketEventSource,
    RecalculateRequest,
    RecommendedActions,
    RequestEventOut,
)
from xray.core.errors import Conflict, NotFound, ServiceUnavailable, TooManyRequests, UnprocessableData
from xray.core.ids import uuid7
from xray.core.schemas import JobRef, Page, Provenance
from xray.core.timeutil import TASHKENT, tashkent_today, utcnow
from xray.db.schema import ana, hyp, ops, ref
from xray.modules.explanation import service as explanation_service
from xray.modules.hypotheses import asof, context, engine, sources, store
from xray.modules.hypotheses.canonical import sha256_of
from xray.modules.hypotheses.evaluators.base import DnaSet, RecordIn
from xray.modules.hypotheses.events import NormalizedEvent, ResolvedSource, normalize
from xray.modules.hypotheses.registry import EVALUATION_ORDER, Registry, load_registry
from xray.modules.investigations import api
from xray.modules.investigations.api import Actor
from xray.modules.market_dna import service as dna_service
from xray.modules.ops.jobs import enqueue
from xray.modules.screening.stats.obs_series import entities
from xray.warehouse.access import current_snapshot_id, open_snapshot

JOB_KIND = "hypotheses.evaluate"
MAX_ACTIVE_JOBS = 3  # queued or running evaluation jobs per user
MAX_RUNS_PER_HOUR = 30  # runs and active jobs per user in a rolling hour
MATRIX_NOTE_UZ = "Baholash — tahlil uchun yo‘nalish, huquqbuzarlik xulosasi emas; holatlar raqamli baho bilan ifodalanmaydi."
ACTIONS_NOTE_UZ = (
    "Tizim korxonalarga murojaat qilmaydi va qaror chiqarmaydi; harakatlar vakolatli xodim tomonidan."
)
DISCLAIMER_UZ = (
    "Statistik signallar va gipoteza baholari tahlilchi uchun yo‘nalish, huquqbuzarlik xulosasi emas. "
    "Bu mustaqil tahliliy vosita: davlat yoki birja xizmati emas."
)
SYNTHETIC_LABEL_UZ = "Ma’lumot: tashkilotchi registri — sintetik baholash ma’lumoti (birja ulgurji bitimlari); chakana narx emas."
NO_RUN_NOTE_UZ = "Bu voqea hali baholanmagan."
REQUEST_TRANSITIONS: dict[str, frozenset[str]] = {
    "proposed": frozenset({"requested", "received", "not_needed"}),
    "requested": frozenset({"received", "not_needed", "proposed"}),
    "received": frozenset({"under_review", "requested"}),
    "under_review": frozenset({"accepted", "rejected"}),
    "rejected": frozenset({"requested", "proposed"}),
    "not_needed": frozenset({"proposed"}),
    "accepted": frozenset(),
}
_RECORDS = TypeAdapter(list[AnalystRecord])


# ------------------------------------------------------------------------------------------------------ helpers


def _uuid(value: str | UUID, what: str, code: str) -> UUID:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except ValueError:
        raise NotFound(f"{what} topilmadi.", code=code) from None


def _day_end(day: date) -> datetime:
    """The first instant after `day` in Tashkent: what is known "by" a date."""
    return datetime.combine(day + timedelta(days=1), time.min, TASHKENT).astimezone(UTC)


def _page(items: list[Any], total: int, limit: int, offset: int) -> Page[Any]:
    return Page(items=items, total=total, limit=limit, offset=offset)


def _event(conn: Connection, case_id: UUID, event_id: str | UUID) -> RowMapping:
    row = store.event_row(conn, _uuid(event_id, "Voqea", "market_event_not_found"))
    if row is None or row["case_id"] != case_id:
        raise NotFound("Voqea topilmadi.", code="market_event_not_found")
    return row


def _run(conn: Connection, case_id: UUID, run_id: str | UUID) -> RowMapping:
    row = store.run_row(conn, _uuid(run_id, "Baholash", "hypothesis_run_not_found"))
    if row is None or row["case_id"] != case_id:
        raise NotFound("Baholash topilmadi.", code="hypothesis_run_not_found")
    return row


DNA_NONE_UZ = "Bu birlik va mahsulot uchun {day} holatiga saqlangan DNK parametrlari yo‘q."
DNA_OTHER_CLASS_UZ = "Bu birlikning DNK parametrlari boshqa ma’lumot sinfida: sinflar aralashtirilmaydi."


def _snapshot_path(conn: Connection, snapshot_id: str) -> str:
    S = ana.snapshots
    row = conn.execute(
        select(S.c.path).where(S.c.id == snapshot_id, S.c.status.in_(("ready", "retired")))
    ).first()
    if row is None or row.path is None:
        raise NotFound("Snapshot topilmadi yoki tayyor emas.", code="snapshot_not_found")
    if not Path(str(row.path)).exists():
        raise ServiceUnavailable("Tahliliy snapshot fayli topilmadi.", code="snapshot_missing")
    return str(row.path)


def _case_of(
    conn: Connection,
    actor: Actor,
    case_id: UUID,
    need: Literal["read", "edit"],
    *,
    what: str,
    code: str,
    lock: bool = False,
) -> None:
    """Case access for an object reached by its own id: a case the actor may not see answers with the object's own
    404, so the object's existence is not disclosed (security review)."""
    try:
        api.require_case(conn, actor, case_id, need, lock=lock)
    except NotFound as exc:
        if exc.code != "case_not_found":
            raise
        raise NotFound(f"{what} topilmadi.", code=code) from None


def _lock(conn: Connection, key: str) -> None:
    """A transaction-scoped advisory lock. The order is the same on every path: the user's limit lock, then the
    event lock, then case rows (investigations.api), so two transactions never wait on each other in reverse."""
    conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": key})


def _event_lock(conn: Connection, event_id: UUID) -> None:
    """Serialises the runs of one event: the latest-run check of a recalculation and the run order."""
    _lock(conn, f"hyp.event:{event_id}")


def _actor_ref(conn: Connection, actor: Actor) -> Any:
    return store.users(conn, [actor.user_id])[actor.user_id]


# ------------------------------------------------------------------------------------------------------ registry


def registry_list() -> list[HypothesisDefinitionOut]:
    registry = load_registry()
    return [registry.get(h) for h in EVALUATION_ORDER if h in registry.definitions]


def registry_get(hypothesis_id: str) -> HypothesisDefinitionOut:
    registry = load_registry()
    if hypothesis_id not in registry.definitions:
        raise NotFound("Gipoteza topilmadi.", code="hypothesis_not_found")
    return registry.get(hypothesis_id)


def _known_hypotheses(registry: Registry, ids: list[str]) -> None:
    unknown = sorted(set(ids) - set(registry.definitions))
    if unknown:
        raise NotFound(
            f"Gipoteza topilmadi: {', '.join(unknown)}.", code="hypothesis_not_found", extra={"ids": unknown}
        )


# ------------------------------------------------------------------------------------------------------ events


def resolve_source(
    conn: Connection, actor: Actor, case_id: UUID | None, req: MarketEventSource
) -> ResolvedSource:
    """The event's source, resolved from its owner's stored record (a signal or a surveillance episode); an analyst
    interval carries everything itself."""
    if req.origin == "signal":
        return sources.from_signal(conn, actor, case_id, req)
    if req.origin == "surveillance_episode":
        return sources.from_episode(conn, actor, req)
    if req.origin == "simulation_run":
        # Not built: a simulated path is not stored as observations a snapshot can normalize (reported to the lead).
        raise UnprocessableData(
            "Simulyatsiya runidan voqea yaratish hali qurilmagan; tahlilchi oralig‘ini kiriting.",
            code="event_origin_not_available",
        )
    assert req.dataset_id and req.product_key and req.observation_start and req.observation_end  # validator
    return ResolvedSource(
        origin=EventOriginRef(origin="analyst_interval"),
        event_type=req.event_type or "analyst_interval",
        dataset_id=req.dataset_id,
        product_key=req.product_key,
        price_type=req.price_type,
        entity_ids=list(req.entity_ids),
        observation_start=req.observation_start,
        observation_end=req.observation_end,
        baseline_start=req.baseline_start,
        mode=req.mode,
        market_id=req.market_id,
        note=req.note,
    )


def _demo(con: Any, dataset_id: str) -> bool:
    """Decision 53: the dataset is labelled demo data when the snapshot lists it in meta.dataset_demo (contract
    2.5.0); an older snapshot has no such table and no demo data."""
    has = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'meta' AND table_name = 'dataset_demo'"
    ).fetchone()[0]
    if not has:
        return False
    return (
        con.execute("SELECT count(*) FROM meta.dataset_demo WHERE dataset_id = ?", [dataset_id]).fetchone()[0]
        > 0
    )


def _publication(con: Any, dataset_id: str) -> dict[str, Any]:
    """The dataset's publication lag as the snapshot states it (none before contract 2.4.0: unknown)."""
    has = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'meta'"
        " AND table_name = 'dataset_publication'"
    ).fetchone()[0]
    if not has:
        return {}
    row = con.execute(
        "SELECT publication_lag_days, basis, lag_kind FROM meta.dataset_publication WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()
    if row is None:
        return {}
    return {"publication_lag_days": row[0], "publication_basis": row[1], "publication_lag_kind": row[2]}


def _normalize(ctx: Any, src: ResolvedSource, event_id: str, case_id: str | None) -> NormalizedEvent:
    out = normalize(ctx, src, event_id=event_id, case_id=case_id, **_publication(ctx.duck(), src.dataset_id))
    if _demo(ctx.duck(), src.dataset_id):
        return NormalizedEvent(
            out.event.model_copy(update={"demo": True}), out.observation_ids, out.available_from
        )
    return out


def preview_event(conn: Connection, actor: Actor, ctx: Any, req: MarketEventSource) -> MarketEvent:
    """The event as it would be stored on the current snapshot (nothing is stored)."""
    return _normalize(ctx, resolve_source(conn, actor, None, req), "preview", None).event


def create_event(
    conn: Connection, actor: Actor, ctx: Any, case_id: UUID, req: MarketEventSource
) -> MarketEvent:
    case = api.require_case(conn, actor, case_id, "edit")
    normalized = _normalize(ctx, resolve_source(conn, actor, case_id, req), str(uuid7()), str(case_id))
    event_class = normalized.event.data_origin.value
    api.check_family(api.case_classes(conn, case_id), [event_class])
    if normalized.event.demo and not case.get("demo", False):
        # Decision 53: demo data lives only in seeded demo cases, never next to a real investigation's data.
        raise UnprocessableData(
            "Namuna ma’lumot (demo) voqeasi faqat namuna tekshiruvga qo‘shiladi.",
            code="demo_event_on_real_case",
        )
    created_at = utcnow()
    event = normalized.event.model_copy(
        update={"created_by": _actor_ref(conn, actor), "created_at": created_at}
    )
    stored = store.insert_event(
        conn,
        NormalizedEvent(event, normalized.observation_ids, normalized.available_from),
        origin=req.origin,
        created_by=actor.user_id,
        created_at=created_at,
    )
    api.record_event(
        conn,
        actor,
        case_id,
        "hypothesis.event_created",
        {
            "event_id": stored.event_id,
            "event_type": stored.event_type,
            "product_key": stored.product_key,
            "period": [stored.observation_start, stored.observation_end],
            "observations": stored.source_observation_count,
            "data_class": event_class,
            "origin": req.origin,
            "demo": stored.demo,
        },
    )
    return stored


def list_events(conn: Connection, actor: Actor, case_id: UUID, limit: int, offset: int) -> Page[MarketEvent]:
    api.require_case(conn, actor, case_id, "read")
    M = hyp.market_events
    total = conn.execute(select(func.count()).select_from(M).where(M.c.case_id == case_id)).scalar_one()
    rows = conn.execute(
        select(M)
        .where(M.c.case_id == case_id)
        .order_by(M.c.created_at.desc(), M.c.id.desc())
        .limit(limit)
        .offset(offset)
    ).mappings()
    return _page([store.event_out(r) for r in rows], total, limit, offset)


# ------------------------------------------------------------------------------------------------------ evaluation


def check_limits(conn: Connection, user_id: UUID, *, background: bool) -> None:
    """At most MAX_ACTIVE_JOBS queued or running jobs and MAX_RUNS_PER_HOUR runs per user. The user's lock is held to
    the end of the transaction, so concurrent requests count one after another (security review)."""
    _lock(conn, f"hyp.limit:{user_id}")
    J = ops.jobs
    active = conn.execute(
        select(func.count())
        .select_from(J)
        .where(J.c.kind == JOB_KIND, J.c.status.in_(("queued", "running")), J.c.created_by == user_id)
    ).scalar_one()
    H = hyp.hypothesis_runs
    recent = conn.execute(
        select(func.count())
        .select_from(H)
        .where(H.c.created_by == user_id, H.c.created_at > utcnow() - timedelta(hours=1))
    ).scalar_one()
    if (background and active >= MAX_ACTIVE_JOBS) or recent + active >= MAX_RUNS_PER_HOUR:
        raise TooManyRequests(
            f"Baholash cheklovi: navbatda ko‘pi bilan {MAX_ACTIVE_JOBS} ta, soatiga {MAX_RUNS_PER_HOUR} ta run.",
            code="evaluate_limit",
        )


def _dna_sets(conn: Connection, snapshot_id: str, path: str, event: MarketEvent) -> list[DnaSet]:
    """Each listed enterprise's stored market DNA parameter set known by the event start, as the price explanation
    reads it (decision 42), or DNA's reason there is none. Looked up once for the run, so the run keeps the id it saw
    even when a newer set is estimated later. A set of another data class is never used."""
    if not event.enterprise_ids:
        return []
    out: list[DnaSet] = []
    con = open_snapshot(snapshot_id, path)
    try:
        for entity_id in event.enterprise_ids:
            try:
                found = dna_service.parameter_set(
                    conn,
                    con,
                    dataset_id=event.source_dataset_ids[0],
                    entity_id=entity_id,
                    product_key=event.product_key,
                    price_type=event.price_type,
                    as_of=event.observation_start,
                )
            except (NotFound, UnprocessableData) as exc:
                # DNA's own text names its API path; the analyst reads a plain sentence instead
                reason = (
                    DNA_NONE_UZ.format(day=f"{event.observation_start:%d.%m.%Y}")
                    if exc.code == "dna_parameters_not_found"
                    else exc.detail
                )
                out.append(DnaSet(entity_id=entity_id, profile=None, reason_uz=reason))
                continue
            if found.context.provenance != event.data_origin:
                out.append(DnaSet(entity_id=entity_id, profile=None, reason_uz=DNA_OTHER_CLASS_UZ))
                continue
            out.append(DnaSet(entity_id=entity_id, profile=found))
    finally:
        con.close()
    return out


def _as_of(ev: RowMapping, requested: date | None) -> date:
    as_of = requested or ev["available_from"]
    if as_of < ev["available_from"]:
        raise UnprocessableData(
            f"as_of {ev['available_from']} dan oldin bo‘lishi mumkin emas: voqea u paytda hali ma’lum emas edi.",
            code="invalid_as_of",
            extra={"available_from": ev["available_from"].isoformat()},
        )
    if as_of > tashkent_today():
        raise UnprocessableData("as_of kelajakdagi sana bo‘lishi mumkin emas.", code="invalid_as_of")
    return as_of


def frozen_links(conn: Connection, as_of: date, start: date, end: date) -> list[tuple[str, str, str]]:
    """Verified ownership links known by the end of the as-of day and not retracted by then, valid at any time in
    [start, end], as (parent_inn, child_inn, kind): the set a run freezes (review N1)."""
    L = ref.ownership_links
    parent = ref.legal_entities.alias("parent")
    child = ref.legal_entities.alias("child")
    known_by = _day_end(as_of)
    rows = conn.execute(
        select(parent.c.tin, child.c.tin, L.c.kind)
        .select_from(
            L.join(parent, parent.c.id == L.c.parent_entity_id).join(child, child.c.id == L.c.child_entity_id)
        )
        .where(
            L.c.created_at < known_by,
            or_(L.c.retracted_at.is_(None), L.c.retracted_at >= known_by),
            parent.c.tin.is_not(None),
            child.c.tin.is_not(None),
            or_(L.c.valid_from.is_(None), L.c.valid_from <= end),
            or_(L.c.valid_to.is_(None), L.c.valid_to >= start),
        )
    ).all()
    return sorted({(str(a), str(b), str(k)) for a, b, k in rows})


def _record_status(conn: Connection, record_ids: list[UUID]) -> dict[UUID, RowMapping]:
    if not record_ids:
        return {}
    E = hyp.analyst_record_events
    return {
        r["record_id"]: r for r in conn.execute(select(E).where(E.c.record_id.in_(record_ids))).mappings()
    }


def _active_records(conn: Connection, event_id: UUID) -> list[RecordIn]:
    A = hyp.analyst_records
    rows = list(
        conn.execute(select(A).where(A.c.event_id == event_id).order_by(A.c.created_at, A.c.id)).mappings()
    )
    ended = _record_status(conn, [r["id"] for r in rows])
    return [
        RecordIn(
            record_id=str(r["id"]),
            data_class=Provenance(r["data_class"]),
            hypothesis_ids=tuple(r["hypothesis_ids"]),
            rows=tuple(_RECORDS.validate_python(r["records"])),
            verified=r["verified"],
            title=r["title"],
            document_sha256=r["document_sha256"],
            attachment_evidence_id=str(r["attachment_evidence_id"]) if r["attachment_evidence_id"] else None,
            entered_on=r["created_at"].astimezone(TASHKENT).date(),
        )
        for r in rows
        if r["id"] not in ended
    ]


def _source_versions(view: asof.AsOfView, ctx: Any, result: engine.EngineResult) -> list[DatasetVersion]:
    """The datasets and files the run read (the event's own rows included), with each file's retrieval date and
    each dataset's publication lag as the snapshot states them."""
    event_files = {str(f) for f in ctx.rows["file_id"]} if "file_id" in ctx.rows else set()
    files = sorted({*result.files_read, *event_files})
    datasets = {*result.datasets_read, *ctx.event.source_dataset_ids}
    con = view.con
    by_dataset: dict[str, list[EventSourceFile]] = {}
    if files:
        marks = ", ".join("?" for _ in files)
        for file_id, dataset_id, name, sha in con.execute(
            f"SELECT file_id, dataset_id, name, sha256 FROM meta.source_files WHERE file_id IN ({marks})"
            " ORDER BY file_id",
            files,
        ).fetchall():
            datasets.add(str(dataset_id))
            by_dataset.setdefault(str(dataset_id), []).append(
                EventSourceFile(
                    file_id=str(file_id),
                    name=str(name),
                    sha256=str(sha),
                    retrieved_at=view.retrieved.get(str(file_id)),
                )
            )
    classes = dict(con.execute("SELECT dataset_id, provenance FROM meta.datasets").fetchall())
    out = []
    for dataset_id in sorted(datasets):
        if dataset_id not in classes:
            continue
        publication = view.publication(dataset_id)
        out.append(
            DatasetVersion(
                dataset_id=dataset_id,
                data_class=Provenance(classes[dataset_id]),
                snapshot_id=view.snapshot_id,
                source_files=by_dataset.get(dataset_id, []),
                publication_lag_days=publication.lag_days,
                publication_basis=publication.basis,
            )
        )
    return out


def evaluate(
    conn: Connection, actor: Actor, case_id: UUID, req: EvaluateRequest
) -> HypothesisRunOut | JobRef:
    api.require_case(conn, actor, case_id, "edit")
    ev = _event(conn, case_id, req.event_id)
    _known_hypotheses(load_registry(), list(req.hypothesis_ids))
    as_of = _as_of(ev, req.as_of)
    snapshot_id = req.snapshot_id or ev["snapshot_id"]
    _snapshot_path(conn, snapshot_id)
    check_limits(conn, actor.user_id, background=req.background)
    if req.background:
        payload = {
            "case_id": str(case_id),
            "event_id": str(ev["id"]),
            "hypothesis_ids": list(req.hypothesis_ids),
            "as_of": as_of.isoformat(),
            "snapshot_id": snapshot_id,  # pinned at enqueue
            "user_id": str(actor.user_id),
        }
        job_id = enqueue(conn, JOB_KIND, payload, created_by=actor.user_id, max_attempts=1)
        return JobRef(job_id=str(job_id), status="queued", kind=JOB_KIND)
    return run_evaluation(
        conn,
        actor,
        ev,
        snapshot_id=snapshot_id,
        as_of=as_of,
        hypothesis_ids=list(req.hypothesis_ids),
        trigger="initial",
    )


def run_job(conn: Connection, actor: Actor, payload: dict[str, Any], job_id: UUID) -> HypothesisRunOut:
    """The queued evaluation, on the snapshot pinned at enqueue; access is checked again for the actor as they are
    now."""
    case_id = UUID(payload["case_id"])
    api.require_case(conn, actor, case_id, "edit")
    ev = _event(conn, case_id, payload["event_id"])
    return run_evaluation(
        conn,
        actor,
        ev,
        snapshot_id=payload["snapshot_id"],
        as_of=date.fromisoformat(payload["as_of"]),
        hypothesis_ids=list(payload["hypothesis_ids"]),
        trigger="initial",
        job_id=job_id,
    )


def run_evaluation(
    conn: Connection,
    actor: Actor,
    ev: RowMapping,
    *,
    snapshot_id: str,
    as_of: date,
    hypothesis_ids: list[str],
    trigger: str,
    parent: RowMapping | None = None,
    pinned_versions: dict[str, str] | None = None,
    inherited_from: dict[str, str] | None = None,
    reason: str | None = None,
    job_id: UUID | None = None,
) -> HypothesisRunOut:
    _event_lock(conn, ev["id"])  # runs of one event are ordered: created_at order is commit order
    registry = load_registry()
    store.seed_registry(conn, registry)
    case_id: UUID = ev["case_id"]
    event = store.event_out(ev)
    path = _snapshot_path(conn, snapshot_id)
    run_id = uuid7()
    created_at = (
        utcnow()
    )  # before the records are read: a record entered meanwhile reads as a change since the run
    records = _active_records(conn, ev["id"])
    links = frozen_links(conn, as_of, event.baseline_period.start, event.observation_end)
    dna_sets = _dna_sets(conn, snapshot_id, path, event)
    view = asof.build_view(
        path,
        snapshot_id,
        as_of,
        event.product_id,
        observation_end=event.observation_end,
        ownership_links=links,
    )
    try:
        store_explanation: Callable[[Any], str | None] = lambda e: str(  # noqa: E731
            explanation_service.store(conn, e, actor.user_id, job_id)
        )
        # run_key: the canonical identity of the run's inputs (the event content, observation set included);
        # never the run id, so equal inputs give equal model evidence keys and result hashes.
        ctx = context.build_context(
            view,
            event,
            store.event_observation_ids(conn, ev["id"]),
            records,
            ev["content_sha256"],
            store_explanation,
            dna_sets,
        )
        result = engine.evaluate(
            ctx,
            registry,
            hypothesis_ids=hypothesis_ids,
            run_id=str(run_id),
            case_id=str(case_id),
            now=created_at,
            pinned_versions=pinned_versions,
        )
        versions = _source_versions(view, ctx, result)
    finally:
        view.close()
    store.insert_run(
        conn,
        store.RunInput(
            run_id=run_id,
            case_id=case_id,
            event_id=ev["id"],
            parent_run_id=parent["id"] if parent is not None else None,
            trigger=trigger,
            mode=ev["mode"],
            data_class=ev["data_class"],
            snapshot_id=snapshot_id,
            as_of=as_of,
            source_versions=versions,
            record_ids=[r.record_id for r in records],
            ownership_links=links,
            inherited_from=inherited_from or {},
            job_id=job_id,
            created_by=actor.user_id,
            created_at=created_at,
            reason=reason,
        ),
        result,
    )
    api.record_event(
        conn,
        actor,
        case_id,
        "hypothesis.run_completed",
        {
            "run_id": run_id,
            "event_id": ev["id"],
            "trigger": trigger,
            "snapshot_id": snapshot_id,
            "as_of": as_of,
            "status": "partial" if result.partial else "succeeded",
            "evaluated": len(result.evaluations),
            "parent_run_id": parent["id"] if parent is not None else None,
            "reason": reason,
        },
    )
    row = store.run_row(conn, run_id)
    assert row is not None
    return HypothesisRunOut(
        **_summary(conn, row, registry).model_dump(), evaluations=store.evaluations_of(conn, run_id)
    )


def _changed_records(conn: Connection, run: RowMapping) -> tuple[set[str], list[str]]:
    """Records of the run's event added after it, and records it used that were withdrawn or superseded since:
    (the hypotheses they name, the record ids)."""
    A = hyp.analyst_records
    E = hyp.analyst_record_events
    added = conn.execute(  # a record added and already withdrawn or superseded since changes nothing
        select(A.c.id, A.c.hypothesis_ids).where(
            A.c.event_id == run["event_id"],
            A.c.created_at > run["created_at"],
            ~exists().where(E.c.record_id == A.c.id),
        )
    ).all()
    used = [UUID(i) for i in run["analyst_record_ids"]]
    ended = (
        conn.execute(
            select(A.c.id, A.c.hypothesis_ids)
            .join(E, E.c.record_id == A.c.id)
            .where(A.c.id.in_(used), E.c.at > run["created_at"])
        ).all()
        if used
        else []
    )
    hids = {h for r in [*added, *ended] for h in r.hypothesis_ids}
    return hids, sorted({str(r.id) for r in [*added, *ended]})


def recalculate(conn: Connection, actor: Actor, case_id: UUID, req: RecalculateRequest) -> HypothesisRunOut:
    """A new run on the parent's snapshot (or, explicitly, the current one) at the parent's as_of. Only the event's
    latest run can be recalculated (409 run_superseded_input). Hypotheses not recalculated are inherited by
    evaluation id; the parent and its evidence are never changed."""
    api.require_case(conn, actor, case_id, "edit")
    parent = _run(conn, case_id, req.run_id)
    registry = load_registry()
    _known_hypotheses(registry, list(req.hypothesis_ids))
    check_limits(conn, actor.user_id, background=False)
    _event_lock(conn, parent["event_id"])  # no other run of the event can start until this one commits
    latest = store.latest_run_row(conn, parent["event_id"])
    if latest is not None and latest["id"] != parent["id"]:
        raise Conflict(
            "Bu voqea uchun keyinroq run mavjud: oxirgisini qayta hisoblang.",
            code="run_superseded_input",
            extra={"latest_run_id": str(latest["id"])},
        )
    ev = _event(conn, case_id, parent["event_id"])
    affected, _ = _changed_records(conn, parent)
    E = hyp.hypothesis_evaluations
    parent_evaluations = {
        r.hypothesis_id: r.id
        for r in conn.execute(select(E.c.hypothesis_id, E.c.id).where(E.c.run_id == parent["id"]))
    }
    evaluated_before = {**dict(parent["inherited_from"]), **parent_evaluations}
    # The version each hypothesis was last evaluated with, inherited ones included (code review 7).
    used_versions = {
        r.hypothesis_id: r.hypothesis_version
        for r in conn.execute(
            select(E.c.hypothesis_id, E.c.hypothesis_version).where(
                E.c.id.in_(list(evaluated_before.values()))
            )
        )
    }
    newer = {
        h for h, v in used_versions.items() if h in registry.definitions and registry.active(h).version != v
    }
    default = affected | newer if req.registry == "current" else affected
    wanted = list(req.hypothesis_ids) or sorted(default & set(evaluated_before)) or sorted(evaluated_before)
    if req.snapshot == "current":
        snapshot_id = current_snapshot_id()
        if snapshot_id is None:
            raise NotFound("Joriy snapshot yo‘q.", code="snapshot_not_found")
    else:
        snapshot_id = parent["snapshot_id"]
    chosen = engine.selection(registry, wanted)
    if snapshot_id != parent["snapshot_id"]:
        trigger = "snapshot_update"
    elif req.registry == "current" and newer & set(chosen):
        trigger = "registry_update"
    elif affected:
        trigger = "evidence_update"
    else:
        trigger = "recalculate"
    inherited = {h: e for h, e in evaluated_before.items() if h not in chosen}
    # "parent": every recalculated hypothesis keeps the version it was evaluated with; "current": the active ones.
    pinned = {} if req.registry == "current" else {h: v for h, v in used_versions.items() if h in chosen}
    return run_evaluation(
        conn,
        actor,
        ev,
        snapshot_id=snapshot_id,
        as_of=parent["as_of"],
        hypothesis_ids=wanted,
        trigger=trigger,
        parent=parent,
        pinned_versions=pinned,
        inherited_from=inherited,
        reason=req.reason,
    )


# ------------------------------------------------------------------------------------------------------ reading runs


def _stale_reasons(conn: Connection, row: RowMapping, registry: Registry, current: str | None) -> list[str]:
    reasons = []
    _, changed = _changed_records(conn, row)
    if changed:
        reasons.append(
            f"Rundan keyin tahlilchi yozuvlari o‘zgargan ({len(changed)} ta): qayta hisoblash mumkin."
        )
    newer = sorted(
        f"{h} {registry.active(h).version}"
        for h, v in dict(row["registry_versions"]).items()
        if h in registry.definitions and registry.active(h).version != v
    )
    if newer:
        reasons.append(
            f"Registrda yangi versiya: {', '.join(newer)} (joriy registr bilan qayta hisoblash mumkin)."
        )
    if current is not None and current != row["snapshot_id"]:
        reasons.append(f"Joriy snapshot boshqa ({current}); bu run {row['snapshot_id']} ustida.")
    return reasons


def _event_demo(conn: Connection, event_id: UUID) -> bool:
    ev = store.event_row(conn, event_id)
    return bool(ev is not None and ev["event"].get("demo", False))


def _summary(
    conn: Connection, row: RowMapping, registry: Registry | None = None, demo: bool | None = None
) -> HypothesisRunSummary:
    people = store.users(conn, [row["created_by"]])
    return store.run_summary(
        row,
        people,
        _stale_reasons(conn, row, registry or load_registry(), current_snapshot_id()),
        demo=_event_demo(conn, row["event_id"]) if demo is None else demo,
    )


def list_runs(
    conn: Connection, actor: Actor, case_id: UUID, event_id: str | None, limit: int, offset: int
) -> Page[HypothesisRunSummary]:
    api.require_case(conn, actor, case_id, "read")
    H = hyp.hypothesis_runs
    where = [H.c.case_id == case_id]
    if event_id is not None:
        where.append(H.c.event_id == _event(conn, case_id, event_id)["id"])
    total = conn.execute(select(func.count()).select_from(H).where(*where)).scalar_one()
    rows = list(
        conn.execute(
            select(H).where(*where).order_by(H.c.created_at.desc(), H.c.id.desc()).limit(limit).offset(offset)
        ).mappings()
    )
    registry = load_registry()
    demo = {e: _event_demo(conn, e) for e in {r["event_id"] for r in rows}}  # one lookup per event
    return _page([_summary(conn, r, registry, demo[r["event_id"]]) for r in rows], total, limit, offset)


def _resolve(
    conn: Connection, case_id: UUID, event_id: str | None, run_id: str | None
) -> tuple[RowMapping | None, RowMapping | None]:
    """The event and run a case read shows, one rule for the matrix, graph, requests, actions and report (code
    review 5): the named run, which must belong to event_id when both are given; otherwise the latest run of the
    event, by default the case's latest event. (None, None) when the case has no event."""
    if run_id is not None:
        run = _run(conn, case_id, run_id)
        if event_id is not None and _event(conn, case_id, event_id)["id"] != run["event_id"]:
            raise NotFound("Baholash bu voqeaga tegishli emas.", code="hypothesis_run_not_found")
        return _event(conn, case_id, run["event_id"]), run
    if event_id is not None:
        ev: RowMapping | None = _event(conn, case_id, event_id)
    else:
        M = hyp.market_events
        ev = (
            conn.execute(
                select(M)
                .where(M.c.case_id == case_id)
                .order_by(M.c.created_at.desc(), M.c.id.desc())
                .limit(1)
            )
            .mappings()
            .first()
        )
    if ev is None:
        return None, None
    return ev, store.latest_run_row(conn, ev["id"])


def _target_run(
    conn: Connection, case_id: UUID, run_id: str | None, event_id: str | None = None
) -> RowMapping:
    _, run = _resolve(conn, case_id, event_id, run_id)
    if run is None:
        raise NotFound("Bu voqea hali baholanmagan.", code="hypothesis_run_not_found")
    return run


def _matrix_evaluations(conn: Connection, run: RowMapping) -> list[HypothesisEvaluation]:
    """The run's evaluations and the ones it inherited from earlier runs, in evaluation order."""
    own = store.evaluations_of(conn, run["id"])
    inherited_ids = sorted(dict(run["inherited_from"]).values())
    if inherited_ids:
        E = hyp.hypothesis_evaluations
        rows = list(conn.execute(select(E).where(E.c.id.in_(inherited_ids))).mappings())
        reviews = store.reviews_for(conn, [r["id"] for r in rows])
        own += [store.evaluation_out(r, reviews) for r in rows]
    order = {h: i for i, h in enumerate(EVALUATION_ORDER)}
    return sorted(own, key=lambda e: order.get(e.hypothesis_id, len(order)))


def _request_ranks(conn: Connection, run_id: UUID) -> dict[str, int]:
    S = hyp.evidence_request_snapshots
    return {
        str(r.request_id): r.priority_rank
        for r in conn.execute(select(S.c.request_id, S.c.priority_rank).where(S.c.run_id == run_id))
    }


def _rows(
    conn: Connection, run: RowMapping, evaluations: list[HypothesisEvaluation]
) -> list[HypothesisMatrixRow]:
    definitions = store.stored_definitions(
        conn, ((e.hypothesis_id, e.hypothesis_version) for e in evaluations)
    )
    ranks: dict[
        str, dict[str, int]
    ] = {}  # per run: ranks are ordinals within the run that derived the requests
    rows = []
    for e in evaluations:
        if e.run_id not in ranks:
            ranks[e.run_id] = _request_ranks(conn, UUID(e.run_id))
        order = ranks[e.run_id]
        links = [
            *e.supporting_evidence,
            *e.contradicting_evidence,
            *e.consistent_evidence,
            *e.unresolved_evidence,
        ]
        requests = [r for _, r in sorted((order.get(r, 10**6), r) for r in e.recommended_evidence_requests)]
        rows.append(
            HypothesisMatrixRow(
                evaluation_id=e.evaluation_id,
                hypothesis_id=e.hypothesis_id,
                hypothesis_version=e.hypothesis_version,
                title_uz=e.title_uz,
                mechanism_uz=e.mechanism_uz,
                family=definitions[(e.hypothesis_id, e.hypothesis_version)]["family"],
                evaluation_status=e.evaluation_status,
                evidence_assessment=e.evidence_assessment,
                status_reason_uz=e.status_reason_uz,
                supporting_evidence_ids=[link.evidence_id for link in e.supporting_evidence],
                contradicting_evidence_ids=[link.evidence_id for link in e.contradicting_evidence],
                shared_evidence_ids=sorted({link.evidence_id for link in links if not link.independent}),
                missing_data=[r for r in e.required_data if not r.met],
                method_id=e.method_id,
                method_version=e.method_version,
                competing_hypothesis_ids=list(e.competing_hypothesis_ids),
                gated_by=list(e.gated_by),
                next_request_id=requests[0] if requests else None,
                data_origin=e.data_origin,
                demo=e.demo,
                retrospective=e.retrospective,
            )
        )
    return rows


def matrix(
    conn: Connection, actor: Actor, case_id: UUID, event_id: str | None, run_id: str | None
) -> HypothesisMatrix:
    api.require_case(conn, actor, case_id, "read")
    ev, run = _resolve(conn, case_id, event_id, run_id)
    if ev is None:
        raise NotFound("Bu tekshiruvda voqea yo‘q.", code="market_event_not_found")
    if run is None:
        return HypothesisMatrix(
            case_id=str(case_id), event=store.event_out(ev), run=None, rows=[], note_uz=NO_RUN_NOTE_UZ
        )
    return HypothesisMatrix(
        case_id=str(case_id),
        event=store.event_out(ev),
        run=_summary(conn, run),
        rows=_rows(conn, run, _matrix_evaluations(conn, run)),
        note_uz=MATRIX_NOTE_UZ,
    )


def history(
    conn: Connection,
    actor: Actor,
    case_id: UUID,
    hypothesis_id: str,
    event_id: str | None,
    limit: int,
    offset: int,
) -> Page[HypothesisEvaluation]:
    api.require_case(conn, actor, case_id, "read")
    if hypothesis_id not in load_registry().definitions:
        raise NotFound("Gipoteza topilmadi.", code="hypothesis_not_found")
    E = hyp.hypothesis_evaluations
    where = [E.c.case_id == case_id, E.c.hypothesis_id == hypothesis_id]
    if event_id is not None:
        where.append(E.c.event_id == _event(conn, case_id, event_id)["id"])
    total = conn.execute(select(func.count()).select_from(E).where(*where)).scalar_one()
    rows = list(
        conn.execute(
            select(E).where(*where).order_by(E.c.created_at.desc(), E.c.id.desc()).limit(limit).offset(offset)
        ).mappings()
    )
    reviews = store.reviews_for(conn, [r["id"] for r in rows])
    return _page([store.evaluation_out(r, reviews) for r in rows], total, limit, offset)


def _evaluation(
    conn: Connection, actor: Actor, evaluation_id: str, need: Literal["read", "edit"]
) -> RowMapping:
    row = store.evaluation_row(conn, evaluation_id)
    if row is None:
        raise NotFound("Baho topilmadi.", code="hypothesis_evaluation_not_found")
    _case_of(conn, actor, row["case_id"], need, what="Baho", code="hypothesis_evaluation_not_found")
    return row


def get_evaluation(conn: Connection, actor: Actor, evaluation_id: str) -> HypothesisEvaluation:
    row = _evaluation(conn, actor, evaluation_id, "read")
    return store.evaluation_out(row, store.reviews_for(conn, [row["id"]]))


def _inherited_sources(conn: Connection, run: RowMapping) -> dict[str, RowMapping]:
    """Hypothesis -> the run that evaluated it, for each hypothesis this run inherited (inherited_from names the
    original evaluation, so one hop reaches the run that holds its evidence, relationships and requests)."""
    inherited = dict(run["inherited_from"])
    if not inherited:
        return {}
    E = hyp.hypothesis_evaluations
    pairs = conn.execute(
        select(E.c.hypothesis_id, E.c.run_id).where(E.c.id.in_(sorted(inherited.values())))
    ).all()
    runs: dict[UUID, RowMapping] = {}
    out: dict[str, RowMapping] = {}
    for hypothesis_id, run_id in pairs:
        if run_id not in runs:
            found = store.run_row(conn, run_id)
            assert found is not None  # an evaluation's run is never deleted (RESTRICT)
            runs[run_id] = found
        out[str(hypothesis_id)] = runs[run_id]
    return out


def _graph(run: RowMapping, conn: Connection, hypothesis_id: str | None = None) -> EvidenceGraph:
    nodes, shared = store.graph_of(run)
    relationships = store.relationships_of(conn, run["id"])
    evidence = store.evidence_of(conn, run["id"])
    # An inherited hypothesis keeps its slice of the graph from the run that evaluated it, so every evidence id a
    # matrix row references resolves in this run's graph (its relationships keep that run's id).
    for inherited, source in _inherited_sources(conn, run).items():
        if hypothesis_id is not None and inherited != hypothesis_id:
            continue
        part = _graph(source, conn, inherited)
        node_keys = {(n.ref.node_type, n.ref.node_id) for n in nodes}
        nodes += [n for n in part.nodes if (n.ref.node_type, n.ref.node_id) not in node_keys]
        relationship_ids = {r.relationship_id for r in relationships}
        relationships += [r for r in part.relationships if r.relationship_id not in relationship_ids]
        evidence_ids = {e.evidence_id for e in evidence}
        evidence += [e for e in part.evidence if e.evidence_id not in evidence_ids]
        shared_keys = {(x.evidence_id, tuple(x.hypothesis_ids)) for x in shared}
        shared += [
            x for x in part.shared_evidence if (x.evidence_id, tuple(x.hypothesis_ids)) not in shared_keys
        ]
    if hypothesis_id is not None:
        relationships = [r for r in relationships if r.hypothesis_id == hypothesis_id]
        refs = {(n.node_type, n.node_id) for r in relationships for n in (r.source, r.target)}
        refs.add(("hypothesis", hypothesis_id))
        nodes = [n for n in nodes if (n.ref.node_type, n.ref.node_id) in refs]
        evidence_ids = {i for t, i in refs if t == "evidence"}
        evidence = [e for e in evidence if e.evidence_id in evidence_ids]
        shared = [s for s in shared if hypothesis_id in s.hypothesis_ids]
    return EvidenceGraph(
        case_id=str(run["case_id"]),
        run_id=str(run["id"]),
        event_id=str(run["event_id"]),
        nodes=nodes,
        relationships=relationships,
        evidence=evidence,
        shared_evidence=shared,
    )


def evaluation_evidence(conn: Connection, actor: Actor, evaluation_id: str) -> EvidenceGraph:
    row = _evaluation(conn, actor, evaluation_id, "read")
    run = store.run_row(conn, row["run_id"])
    assert run is not None
    return _graph(run, conn, row["hypothesis_id"])


def evidence_graph(
    conn: Connection, actor: Actor, case_id: UUID, run_id: str | None, event_id: str | None = None
) -> EvidenceGraph:
    api.require_case(conn, actor, case_id, "read")
    return _graph(_target_run(conn, case_id, run_id, event_id), conn)


def _requests(conn: Connection, run: RowMapping) -> list[EvidenceRequest]:
    """The run's request snapshot, then the requests an inherited hypothesis recommends, from the snapshot of the run
    that evaluated it (that run's id, rank and availability; ranks are ordinals within their own run)."""
    own = _request_snapshot(conn, run)
    seen = {r.request_id for r in own}
    by_source: dict[UUID, tuple[RowMapping, set[str]]] = {}
    for inherited, source in _inherited_sources(conn, run).items():
        by_source.setdefault(source["id"], (source, set()))[1].add(inherited)
    out = list(own)
    for source, hypotheses in by_source.values():
        for request in _request_snapshot(conn, source):
            if request.request_id not in seen and hypotheses.intersection(request.hypothesis_ids):
                seen.add(request.request_id)
                out.append(request)
    return out


def _request_snapshot(conn: Connection, run: RowMapping) -> list[EvidenceRequest]:
    """One run's own request snapshot (rank, reason, availability as derived then) with each request's current
    review status and full history."""
    S = hyp.evidence_request_snapshots
    R = hyp.evidence_requests
    rows = list(
        conn.execute(
            select(
                S, R.c.review_status, R.c.created_at.label("request_created_at"), R.c.updated_at, R.c.event_id
            )
            .join(R, R.c.id == S.c.request_id)
            .where(S.c.run_id == run["id"])
            .order_by(S.c.priority_rank)
        ).mappings()
    )
    ids = [r["request_id"] for r in rows]
    Ev = hyp.evidence_request_events
    events = (
        list(conn.execute(select(Ev).where(Ev.c.request_id.in_(ids)).order_by(Ev.c.at, Ev.c.id)).mappings())
        if ids
        else []
    )
    people = store.users(conn, (e["actor_id"] for e in events))
    history: dict[UUID, list[RequestEventOut]] = {}
    for e in events:
        history.setdefault(e["request_id"], []).append(
            RequestEventOut(
                at=e["at"],
                actor=people.get(e["actor_id"]) if e["actor_id"] else None,
                from_status=e["from_status"],
                to_status=e["to_status"],
                note=e["note"],
                evidence_id=str(e["record_id"]) if e["record_id"] else None,
            )
        )
    return [
        EvidenceRequest(
            **r["body"],
            request_id=str(r["request_id"]),
            case_id=str(run["case_id"]),
            run_id=str(run["id"]),
            event_id=str(r["event_id"]),
            current_availability=r["current_availability"],
            review_status=r["review_status"],
            priority_rank=r["priority_rank"],
            priority_reason_uz=r["priority_reason"],
            priority_components=r["priority_components"],
            history=history.get(r["request_id"], []),
            created_at=r["request_created_at"],
            updated_at=r["updated_at"],
        )
        for r in rows
    ]


def missing_evidence(
    conn: Connection, actor: Actor, case_id: UUID, run_id: str | None, event_id: str | None = None
) -> list[EvidenceRequest]:
    api.require_case(conn, actor, case_id, "read")
    return [
        r
        for r in _requests(conn, _target_run(conn, case_id, run_id, event_id))
        if r.current_availability != "available_in_snapshot"
    ]


def recommended_actions(
    conn: Connection, actor: Actor, case_id: UUID, run_id: str | None, event_id: str | None = None
) -> RecommendedActions:
    api.require_case(conn, actor, case_id, "read")
    run = _target_run(conn, case_id, run_id, event_id)
    actions: dict[tuple[str, str], AnalyticalAction] = {}
    for e in _matrix_evaluations(conn, run):  # inherited evaluations keep their actions
        for a in e.recommended_analytical_actions:
            key = (a.action_id, sha256_of(a.parameters))
            if key in actions:
                merged = sorted({*actions[key].hypothesis_ids, *a.hypothesis_ids})
                actions[key] = actions[key].model_copy(update={"hypothesis_ids": merged})
            else:
                actions[key] = a
    return RecommendedActions(
        case_id=str(case_id),
        run_id=str(run["id"]),
        evidence_requests=_requests(conn, run),
        analytical_actions=[actions[k] for k in sorted(actions)],
        note_uz=ACTIONS_NOTE_UZ,
    )


def report(
    conn: Connection, actor: Actor, case_id: UUID, run_id: str | None, event_id: str | None = None
) -> HypothesisReport:
    api.require_case(conn, actor, case_id, "read")
    run = _target_run(conn, case_id, run_id, event_id)
    ev = _event(conn, case_id, run["event_id"])
    evaluations = _matrix_evaluations(conn, run)
    graph = _graph(run, conn)  # inherited hypotheses included, as the matrix shows them
    evidence, shared = graph.evidence, graph.shared_evidence
    event = store.event_out(ev)
    classes = sorted({event.data_origin, *(e.data_class for e in evidence)}, key=lambda p: p.value)
    limitations = sorted(
        {x for e in evaluations for x in e.limitations_uz} | set(run["retrospective_reasons"])
    )
    if Provenance.synthetic_evaluation in classes:
        limitations.insert(0, SYNTHETIC_LABEL_UZ)
    return HypothesisReport(
        case_id=str(case_id),
        run=_summary(conn, run),
        event=event,
        matrix=_rows(conn, run, evaluations),
        evidence=evidence,
        shared_evidence=shared,
        evidence_requests=_requests(conn, run),
        data_classes=classes,
        limitations_uz=limitations,
        disclaimer_uz=DISCLAIMER_UZ,
        generated_at=utcnow(),
    )


# ------------------------------------------------------------------------------------------------------ records


def _record_out(conn: Connection, row: RowMapping) -> AnalystEvidenceOut:
    ended = _record_status(conn, [row["id"]]).get(row["id"])
    people = store.users(conn, [row["created_by"], row["verified_by"]])
    status: Literal["active", "superseded", "withdrawn"] = "active" if ended is None else ended["kind"]
    return AnalystEvidenceOut(
        record_id=str(row["id"]),
        case_id=str(row["case_id"]),
        event_id=str(row["event_id"]),
        title=row["title"],
        data_class=Provenance(row["data_class"]),
        hypothesis_ids=list(row["hypothesis_ids"]),
        request_id=str(row["request_id"]) if row["request_id"] else None,
        attachment_evidence_id=str(row["attachment_evidence_id"]) if row["attachment_evidence_id"] else None,
        document_sha256=row["document_sha256"],
        records=_RECORDS.validate_python(row["records"]),
        verified=row["verified"],
        verified_by=people.get(row["verified_by"]) if row["verified_by"] else None,
        verified_at=row["verified_at"],
        status=status,
        supersedes=str(row["supersedes"]) if row["supersedes"] else None,
        superseded_by=str(ended["by_record_id"]) if ended is not None and ended["by_record_id"] else None,
        withdrawn_reason=ended["reason"] if ended is not None and ended["kind"] == "withdrawn" else None,
        content_sha256=row["content_sha256"],
        note=row["note"],
        created_by=people[row["created_by"]],
        created_at=row["created_at"],
    )


def _check_rows(ev: RowMapping, records: list[Any], known: set[str]) -> None:
    """Each structured row belongs to the event: an entity of its dataset, its product, a period that overlaps
    [baseline start, today]."""
    event = store.event_out(ev)
    start, end = event.baseline_period.start, tashkent_today()
    problems = []
    for i, r in enumerate(records):
        if r.entity_id not in known:
            problems.append(f"{i}: {r.entity_id} voqea to‘plamida yo‘q")
        product = getattr(r, "product_key", None)
        if product is not None and product != event.product_key:
            problems.append(f"{i}: mahsulot {product} voqeaniki emas")
        period = {
            "promotion": ("promotion_start", "promotion_end"),
            "cost": ("period_start", "period_end"),
        }.get(r.kind)
        if period is not None:
            a, b = getattr(r, period[0]), getattr(r, period[1])
            if a > b:
                problems.append(f"{i}: davr boshi oxiridan keyin")
            elif b < start or a > end:
                problems.append(f"{i}: davr {start}..{end} bilan kesishmaydi")
    if problems:
        raise UnprocessableData(
            "Yozuv voqeaga tegishli emas: " + "; ".join(problems[:10]),
            code="invalid_evidence_record",
            extra={"problems": problems[:50]},
        )


def _request(conn: Connection, case_id: UUID, request_id: str | UUID, *, lock: bool = False) -> RowMapping:
    R = hyp.evidence_requests
    query = select(R).where(R.c.id == _uuid(request_id, "So‘rov", "evidence_request_not_found"))
    row = conn.execute(query.with_for_update() if lock else query).mappings().first()
    if row is None or row["case_id"] != case_id:
        raise NotFound("So‘rov topilmadi.", code="evidence_request_not_found")
    return row


def _active_record(
    conn: Connection, case_id: UUID, record_id: str | UUID, event_id: UUID | None
) -> RowMapping:
    A = hyp.analyst_records
    row = (
        conn.execute(select(A).where(A.c.id == _uuid(record_id, "Yozuv", "analyst_record_not_found")))
        .mappings()
        .first()
    )
    if row is None or row["case_id"] != case_id or (event_id is not None and row["event_id"] != event_id):
        raise NotFound("Yozuv topilmadi.", code="analyst_record_not_found")
    if _record_status(conn, [row["id"]]):
        raise Conflict("Yozuv qaytarib olingan yoki almashtirilgan.", code="record_withdrawn")
    return row


def _transition(
    conn: Connection,
    actor: Actor,
    request: RowMapping,
    to: str,
    *,
    note: str | None,
    record_id: UUID | None,
) -> None:
    current = request["review_status"]
    if to not in REQUEST_TRANSITIONS[current]:
        raise Conflict(
            f"So‘rov holati {current} dan {to} ga o‘tmaydi.",
            code="invalid_request_transition",
            extra={"from": current, "allowed": sorted(REQUEST_TRANSITIONS[current])},
        )
    now = utcnow()
    R = hyp.evidence_requests
    conn.execute(R.update().where(R.c.id == request["id"]).values(review_status=to, updated_at=now))
    conn.execute(
        hyp.evidence_request_events.insert().values(
            request_id=request["id"],
            at=now,
            actor_id=actor.user_id,
            from_status=current,
            to_status=to,
            note=note,
            record_id=record_id,
        )
    )


def create_record(
    conn: Connection, actor: Actor, case_id: UUID, req: AnalystEvidenceCreate
) -> AnalystEvidenceOut:
    # The case row first, as review_request and withdraw_record take it: one lock order (no deadlock with a review of
    # the same request), and a supersede serialised with a withdraw of the same record (code review 2, 3).
    api.require_case(conn, actor, case_id, "edit", lock=True)
    ev = _event(conn, case_id, req.event_id)
    _known_hypotheses(load_registry(), list(req.hypothesis_ids))
    api.check_family(api.case_classes(conn, case_id), [req.data_class.value])
    api.check_family([ev["data_class"]], [req.data_class.value])
    request = _request(conn, case_id, req.request_id, lock=True) if req.request_id else None
    if request is not None and request["event_id"] != ev["id"]:
        raise NotFound("So‘rov bu voqeaga tegishli emas.", code="evidence_request_not_found")
    document_sha256 = None
    attachment_id = None
    if req.attachment_evidence_id is not None:
        found = next(
            (e for e in api.get_case(conn, actor, case_id).evidence if e.id == req.attachment_evidence_id),
            None,
        )
        if found is None:
            raise UnprocessableData("Ilova bu tekshiruvning dalili emas.", code="invalid_evidence_record")
        document_sha256, attachment_id = found.content_sha256, UUID(found.id)
    if req.records:
        con = open_snapshot(ev["snapshot_id"], _snapshot_path(conn, ev["snapshot_id"]))
        try:
            known = set(entities(con, ev["dataset_id"]))
        finally:
            con.close()
        _check_rows(ev, list(req.records), known)
    superseded = _active_record(conn, case_id, req.supersedes, ev["id"]) if req.supersedes else None
    record_id = uuid7()
    now = utcnow()
    content = {
        "event_id": str(ev["id"]),
        "title": req.title,
        "data_class": req.data_class.value,
        "hypothesis_ids": sorted(req.hypothesis_ids),
        "request_id": str(request["id"]) if request is not None else None,
        "attachment_evidence_id": str(attachment_id) if attachment_id else None,
        "document_sha256": document_sha256,
        "records": [r.model_dump(mode="json") for r in req.records],
        "verified": req.verified,
        "supersedes": str(superseded["id"]) if superseded is not None else None,
        "note": req.note,
    }
    conn.execute(
        hyp.analyst_records.insert().values(
            id=record_id,
            case_id=case_id,
            event_id=ev["id"],
            title=req.title,
            data_class=req.data_class.value,
            hypothesis_ids=sorted(req.hypothesis_ids),
            request_id=request["id"] if request is not None else None,
            attachment_evidence_id=attachment_id,
            document_sha256=document_sha256,
            records=content["records"],
            verified=req.verified,
            verified_by=actor.user_id if req.verified else None,
            verified_at=now if req.verified else None,
            supersedes=superseded["id"] if superseded is not None else None,
            note=req.note,
            content_sha256=sha256_of(content),
            created_by=actor.user_id,
            created_at=now,
        )
    )
    if superseded is not None:
        conn.execute(
            hyp.analyst_record_events.insert().values(
                record_id=superseded["id"],
                kind="superseded",
                by_record_id=record_id,
                actor_id=actor.user_id,
                at=now,
            )
        )
    if request is not None and "received" in REQUEST_TRANSITIONS[request["review_status"]]:
        _transition(conn, actor, request, "received", note=None, record_id=record_id)
    api.record_event(
        conn,
        actor,
        case_id,
        "hypothesis.record_added",
        {
            "record_id": record_id,
            "event_id": ev["id"],
            "hypothesis_ids": sorted(req.hypothesis_ids),
            "verified": req.verified,
            "supersedes": superseded["id"] if superseded is not None else None,
        },
    )
    row = (
        conn.execute(select(hyp.analyst_records).where(hyp.analyst_records.c.id == record_id))
        .mappings()
        .one()
    )
    return _record_out(conn, row)


def list_records(
    conn: Connection, actor: Actor, case_id: UUID, limit: int, offset: int
) -> Page[AnalystEvidenceOut]:
    api.require_case(conn, actor, case_id, "read")
    A = hyp.analyst_records
    total = conn.execute(select(func.count()).select_from(A).where(A.c.case_id == case_id)).scalar_one()
    rows = conn.execute(
        select(A)
        .where(A.c.case_id == case_id)
        .order_by(A.c.created_at.desc(), A.c.id.desc())
        .limit(limit)
        .offset(offset)
    ).mappings()
    return _page([_record_out(conn, r) for r in rows], total, limit, offset)


def withdraw_record(
    conn: Connection, actor: Actor, record_id: str, req: AnalystEvidenceWithdraw
) -> AnalystEvidenceOut:
    A = hyp.analyst_records
    row = (
        conn.execute(select(A).where(A.c.id == _uuid(record_id, "Yozuv", "analyst_record_not_found")))
        .mappings()
        .first()
    )
    if row is None:
        raise NotFound("Yozuv topilmadi.", code="analyst_record_not_found")
    _case_of(conn, actor, row["case_id"], "edit", what="Yozuv", code="analyst_record_not_found", lock=True)
    _active_record(conn, row["case_id"], row["id"], None)
    conn.execute(
        hyp.analyst_record_events.insert().values(
            record_id=row["id"], kind="withdrawn", reason=req.reason, actor_id=actor.user_id, at=utcnow()
        )
    )
    api.record_event(
        conn,
        actor,
        row["case_id"],
        "hypothesis.record_withdrawn",
        {"record_id": row["id"], "reason": req.reason},
    )
    return _record_out(conn, row)


# ------------------------------------------------------------------------------------------------------ reviews


def review_request(
    conn: Connection, actor: Actor, request_id: str, req: EvidenceRequestReview
) -> EvidenceRequest:
    R = hyp.evidence_requests
    found = (
        conn.execute(
            select(R.c.case_id).where(R.c.id == _uuid(request_id, "So‘rov", "evidence_request_not_found"))
        )
        .scalars()
        .first()
    )
    if found is None:
        raise NotFound("So‘rov topilmadi.", code="evidence_request_not_found")
    _case_of(conn, actor, found, "edit", what="So‘rov", code="evidence_request_not_found", lock=True)
    request = _request(conn, found, request_id, lock=True)
    record = _active_record(conn, found, req.evidence_id, request["event_id"]) if req.evidence_id else None
    _transition(
        conn, actor, request, req.to, note=req.note, record_id=record["id"] if record is not None else None
    )
    api.record_event(
        conn,
        actor,
        found,
        "hypothesis.request_reviewed",
        {"request_id": request["id"], "from": request["review_status"], "to": req.to},
    )
    S = hyp.evidence_request_snapshots
    H = hyp.hypothesis_runs
    run = (
        conn.execute(
            select(H)
            .join(S, and_(S.c.run_id == H.c.id, S.c.request_id == request["id"]))
            .order_by(H.c.created_at.desc(), H.c.id.desc())
            .limit(1)
        )
        .mappings()
        .one()
    )
    return next(r for r in _requests(conn, run) if r.request_id == str(request["id"]))


def review_evaluation(
    conn: Connection, actor: Actor, evaluation_id: str, req: EvaluationReview
) -> HypothesisEvaluation:
    row = _evaluation(conn, actor, evaluation_id, "edit")
    conn.execute(
        hyp.hypothesis_reviews.insert().values(
            id=uuid7(),
            evaluation_id=row["id"],
            case_id=row["case_id"],
            kind=req.kind,
            note=req.note,
            created_by=actor.user_id,
            created_at=utcnow(),
        )
    )
    api.record_event(
        conn,
        actor,
        row["case_id"],
        "hypothesis.reviewed",
        {"evaluation_id": row["id"], "hypothesis_id": row["hypothesis_id"], "kind": req.kind},
    )
    return store.evaluation_out(row, store.reviews_for(conn, [row["id"]]))
