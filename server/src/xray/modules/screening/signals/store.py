"""Cartel-screening runs (ana.screening_runs, method cartel_screens) and their signals (ana.signals), with triage
state per signal_key (ana.signal_states). Every query is restricted to this method's runs: daily surveillance writes
its own signals to the same table.

ana.signals mapping: metrics = the screen's measured values; entities = sellers with their role (group, control, pair,
subject, largest_seller); priority_components = tier, the tier rule, the kind's magnitude and the rank note;
reliability = independence status, data class, coverage; alternatives = explanations with tested | supported |
unavailable | unresolved; evidence_refs = {"observation_ids": deal ids (at most 500), "observation_count": n}."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import Connection, and_, desc, func, select
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import insert

from xray.contracts.analytics import DEFAULT_DATASET, StrictModel
from xray.core.errors import Conflict, NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.schemas import ApiModel, Page
from xray.core.timeutil import utcnow
from xray.db.schema import ana, inv
from xray.modules.ops import jobs
from xray.modules.screening.signals.screening_run import (
    KIND_LABELS_UZ,
    METHOD_ID,
    METHOD_VERSION,
    SCREEN_VERSIONS,
    SCREENS,
    TIER_RULES_UZ,
    Signal,
)
from xray.modules.screening.signals.screens import PARAMETERS

JOB_KIND = "screening.run"
CHUNK = 1000
Screen = Literal[
    "group_sync",
    "repeated_parallel_movement",
    "price_similarity",
    "single_jump",
    "dispersion_drop",
    "concentration",
    "auction_competition",
]
TriageStatus = Literal["new", "reviewing", "dismissed", "escalated"]
ALL_SCREENS: tuple[Screen, ...] = (
    "group_sync",
    "repeated_parallel_movement",
    "price_similarity",
    "single_jump",
    "dispersion_drop",
    "concentration",
    "auction_competition",
)
assert ALL_SCREENS == SCREENS
NOTE_LEAD_UZ = "Signal — tahlilchi uchun yo‘nalish, qoidabuzarlik xulosasi emas. Tartib — ehtimol emas."


class ScreeningRunRequest(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    snapshot_id: str | None = None  # default: the current snapshot
    screens: list[Screen] = Field(default_factory=lambda: list(ALL_SCREENS), min_length=1)


class ScreeningRunRef(ApiModel):
    job_id: str
    status: str
    kind: str
    run_id: str


class ScreeningRunOut(ApiModel):
    id: str
    snapshot_id: str
    method_id: str
    method_version: str
    dataset_id: str
    params: dict[str, Any]
    status: str
    job_id: str | None
    stats: dict[str, Any]
    error: dict[str, Any] | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class SignalOut(ApiModel):
    id: str
    run_id: str
    signal_key: str
    kind: str
    kind_label_uz: str
    dataset_id: str
    provenance: str
    product_key: str | None
    region_id: str | None
    direction: str | None
    period_start: date
    period_end: date
    selected_date: date | None
    title: str
    metrics: dict[str, Any]
    entities: list[dict[str, Any]]
    priority_rank: int | None
    priority_tier: str
    priority_components: dict[str, Any]
    reliability: dict[str, Any]
    alternatives: list[dict[str, Any]]
    evidence_refs: dict[str, Any]
    status: TriageStatus = "new"
    status_reason: str | None = None
    status_updated_at: datetime | None = None
    case_id: str | None = None  # the investigation case that set or follows this state (kept after it closes)
    note_uz: str = NOTE_LEAD_UZ


class SignalQuery(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    run_id: UUID | None = None  # default: the newest succeeded run of the dataset on the current snapshot
    kind: list[Screen] = Field(default_factory=list)
    product_key: str | None = None
    tier: list[Literal["high", "medium", "low", "info"]] = Field(default_factory=list)
    status: list[TriageStatus] = Field(default_factory=list)
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class TriageRequest(StrictModel):
    status: TriageStatus
    reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _reason(self) -> TriageRequest:
        if self.status in ("dismissed", "escalated") and not (self.reason or "").strip():
            raise ValueError("a reason is required to dismiss or escalate a signal")
        return self


def _ready_snapshot(conn: Connection, snapshot_id: str | None) -> str:
    t = ana.snapshots
    query = select(t.c.id).where(t.c.status == "ready")
    query = query.where(t.c.id == snapshot_id) if snapshot_id else query.where(t.c.is_current)
    found = conn.execute(query).scalar_one_or_none()
    if found is None:
        raise UnprocessableData("Tayyor tahliliy snapshot topilmadi.", code="snapshot_missing")
    return str(found)


def create_run(conn: Connection, req: ScreeningRunRequest, user_id: UUID) -> ScreeningRunRef:
    snapshot_id = _ready_snapshot(conn, req.snapshot_id)
    run_id = uuid7()
    screens = [s for s in SCREENS if s in req.screens]
    job_id = jobs.enqueue(conn, JOB_KIND, {"run_id": str(run_id)}, created_by=user_id, max_attempts=1)
    conn.execute(
        ana.screening_runs.insert().values(
            id=run_id,
            snapshot_id=snapshot_id,
            method_id=METHOD_ID,
            method_version=METHOD_VERSION,
            dataset_id=req.dataset_id,
            params={
                "screens": screens,
                "versions": {s: SCREEN_VERSIONS[s] for s in screens},
                "parameters": {s: PARAMETERS[s] for s in screens if s in PARAMETERS},
            },
            status="queued",
            job_id=job_id,
            triggered_by=user_id,
        )
    )
    return ScreeningRunRef(job_id=str(job_id), status="queued", kind=JOB_KIND, run_id=str(run_id))


def run_row(conn: Connection, run_id: UUID) -> dict[str, Any]:
    r = ana.screening_runs
    row = conn.execute(select(r).where(r.c.id == run_id, r.c.method_id == METHOD_ID)).mappings().first()
    if row is None:
        raise NotFound("Skrining hisobi topilmadi.")
    return dict(row)


def _run_out(row: Any) -> ScreeningRunOut:
    return ScreeningRunOut(
        id=str(row["id"]),
        snapshot_id=row["snapshot_id"],
        method_id=row["method_id"],
        method_version=row["method_version"],
        dataset_id=row["dataset_id"],
        params=dict(row["params"]),
        status=row["status"],
        job_id=str(row["job_id"]) if row["job_id"] else None,
        stats=dict(row["stats"] or {}),
        error=dict(row["error"]) if row["error"] else None,
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


def get_run(conn: Connection, run_id: UUID) -> ScreeningRunOut:
    return _run_out(run_row(conn, run_id))


def list_runs(conn: Connection, dataset_id: str | None, limit: int, offset: int) -> Page[ScreeningRunOut]:
    r = ana.screening_runs
    conds = [r.c.method_id == METHOD_ID]
    if dataset_id:
        conds.append(r.c.dataset_id == dataset_id)
    total = int(conn.execute(select(func.count()).select_from(r).where(*conds)).scalar_one())
    rows = conn.execute(
        select(r).where(*conds).order_by(desc(r.c.created_at), desc(r.c.id)).limit(limit).offset(offset)
    ).mappings()
    return Page(items=[_run_out(x) for x in rows], total=total, limit=limit, offset=offset)


def mark(conn: Connection, run_id: UUID, status: str, **values: Any) -> None:
    r = ana.screening_runs
    if status == "running":
        values.setdefault("started_at", utcnow())
    elif status in ("succeeded", "failed", "cancelled"):
        values.setdefault("finished_at", utcnow())
    conn.execute(r.update().where(r.c.id == run_id).values(status=status, **values))


def save_signals(
    conn: Connection, run_id: UUID, dataset_id: str, provenance: str, signals: list[Signal]
) -> None:
    rows = []
    for rank, s in enumerate(signals, start=1):
        h = s.hit
        rows.append(
            {
                "id": uuid7(),
                "run_id": run_id,
                "signal_key": s.signal_key,
                "kind": h.kind,
                "dataset_id": dataset_id,
                "provenance": provenance,
                "product_key": h.product_key,
                "region_id": None,
                "direction": h.direction,
                "period_start": h.period_start,
                "period_end": h.period_end,
                "selected_date": h.selected_date,
                "title": s.title,
                "metrics": _json(h.metrics),
                "entities": _json(h.entities),
                "priority_rank": rank,
                "priority_tier": s.tier,
                "priority_components": {
                    "tier": s.tier,
                    "tier_rule_uz": TIER_RULES_UZ[h.kind],
                    "magnitude": h.magnitude,
                    "method": SCREEN_VERSIONS[h.kind],
                    "note_uz": "Tartib — daraja, tur, so‘ng turning o‘z kattaligi; ehtimol emas.",
                },
                "reliability": _json(s.reliability),
                "alternatives": _json(h.alternatives),
                "evidence_refs": {"observation_ids": s.evidence_ids, "observation_count": s.evidence_count},
            }
        )
    for i in range(0, len(rows), CHUNK):
        conn.execute(ana.signals.insert(), rows[i : i + CHUNK])


def _json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_json(v) for v in value]
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "item"):  # numpy scalars
        return value.item()
    return value


def _latest_run(conn: Connection, dataset_id: str) -> UUID | None:
    from xray.warehouse.access import current_snapshot_id

    snapshot_id = current_snapshot_id()
    if snapshot_id is None:
        return None
    r = ana.screening_runs
    return conn.execute(
        select(r.c.id)
        .where(
            r.c.method_id == METHOD_ID,
            r.c.dataset_id == dataset_id,
            r.c.snapshot_id == snapshot_id,
            r.c.status == "succeeded",
        )
        .order_by(desc(r.c.finished_at), desc(r.c.id))
        .limit(1)
    ).scalar_one_or_none()


def _signal_out(row: Any) -> SignalOut:
    return SignalOut(
        id=str(row["id"]),
        run_id=str(row["run_id"]),
        signal_key=row["signal_key"],
        kind=row["kind"],
        kind_label_uz=KIND_LABELS_UZ.get(row["kind"], row["kind"]),
        dataset_id=row["dataset_id"],
        provenance=row["provenance"],
        product_key=row["product_key"],
        region_id=row["region_id"],
        direction=row["direction"],
        period_start=row["period_start"],
        period_end=row["period_end"],
        selected_date=row["selected_date"],
        title=row["title"],
        metrics=dict(row["metrics"]),
        entities=list(row["entities"]),
        priority_rank=row["priority_rank"],
        priority_tier=row["priority_tier"],
        priority_components=dict(row["priority_components"]),
        reliability=dict(row["reliability"]),
        alternatives=list(row["alternatives"]),
        evidence_refs=dict(row["evidence_refs"]),
        status=row["state_status"] or "new",
        status_reason=row["state_reason"],
        status_updated_at=row["state_updated_at"],
        case_id=str(row["state_case_id"]) if row["state_case_id"] else None,
    )


def _signals_select() -> Any:
    s, st, r = ana.signals, ana.signal_states, ana.screening_runs
    return select(
        s,
        st.c.status.label("state_status"),
        st.c.reason.label("state_reason"),
        st.c.updated_at.label("state_updated_at"),
        st.c.case_id.label("state_case_id"),
    ).select_from(
        s.join(r, and_(r.c.id == s.c.run_id, r.c.method_id == METHOD_ID)).outerjoin(
            st, st.c.signal_key == s.c.signal_key
        )
    )


def list_signals(conn: Connection, q: SignalQuery) -> Page[SignalOut]:
    run_id = q.run_id or _latest_run(conn, q.dataset_id)
    if run_id is None:
        return Page(items=[], total=0, limit=q.limit, offset=q.offset)
    s, st = ana.signals, ana.signal_states
    conds = [s.c.run_id == run_id]
    if q.kind:
        conds.append(s.c.kind.in_(q.kind))
    if q.product_key:
        conds.append(s.c.product_key == q.product_key)
    if q.tier:
        conds.append(s.c.priority_tier.in_(q.tier))
    if q.status:
        effective = func.coalesce(st.c.status, "new")
        conds.append(effective.in_(q.status))
    base = _signals_select().where(*conds)
    total = int(conn.execute(select(func.count()).select_from(base.subquery())).scalar_one())
    rows = conn.execute(base.order_by(s.c.priority_rank, s.c.id).limit(q.limit).offset(q.offset)).mappings()
    return Page(items=[_signal_out(x) for x in rows], total=total, limit=q.limit, offset=q.offset)


def get_signal(conn: Connection, signal_id: UUID) -> SignalOut:
    row = conn.execute(_signals_select().where(ana.signals.c.id == signal_id)).mappings().first()
    if row is None:
        raise NotFound("Signal topilmadi.")
    return _signal_out(row)


def lock_signal_keys(conn: Connection, keys: Iterable[str]) -> None:
    """The per-signal-key transaction lock that investigations take when they attach signals to a case
    (investigations/service.py _lock_signal_keys): the same SQL and key, so a triage and a case attach on one signal
    run one after the other. Keys in sorted order, so two writers never wait on each other in a cycle. Re-entrant: a
    caller that already holds a key's lock takes it again without waiting."""
    for key in sorted(set(keys)):
        conn.execute(
            sql_text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 716))"), {"k": f"inv.signal|{key}"}
        )


def _open_case(conn: Connection, signal_key: str) -> str | None:
    """The number of an open investigation case that holds this signal (linked to it, or holding its state)."""
    st, c, cs = ana.signal_states, inv.cases, inv.case_signals
    open_ = c.c.status.not_in(CLOSED_CASE_STATUSES)
    linked = conn.execute(
        select(c.c.number)
        .select_from(cs.join(c, c.c.id == cs.c.case_id))
        .where(cs.c.signal_key == signal_key, open_)
        .order_by(c.c.number)
        .limit(1)
    ).scalar()
    if linked is not None:
        return str(linked)
    held = conn.execute(
        select(c.c.number)
        .select_from(st.join(c, c.c.id == st.c.case_id))
        .where(st.c.signal_key == signal_key, open_)
    ).scalar()
    return None if held is None else str(held)


def triage(conn: Connection, signal_id: UUID, req: TriageRequest, user_id: UUID) -> SignalOut:
    """Manual triage. Refused while an open investigation case holds the signal: its state follows the case. The
    signal key's lock is taken before the open-case check and held until the transaction ends, so a concurrent case
    attach either commits first (and the triage is refused) or waits until the triage has committed."""
    current = get_signal(conn, signal_id)
    lock_signal_keys(conn, [current.signal_key])
    case_number = _open_case(conn, current.signal_key)
    if case_number is not None:
        raise Conflict(
            f"Signal ochiq ish ({case_number}) ostida: holati ish orqali o‘zgaradi.",
            code="signal_under_open_case",
        )
    st = ana.signal_states
    values = {
        "signal_key": current.signal_key,
        "status": req.status,
        "reason": (req.reason or "").strip() or None,
        "updated_by": user_id,
        "updated_at": utcnow(),
    }
    conn.execute(
        insert(st)
        .values(**values)
        .on_conflict_do_update(
            index_elements=[st.c.signal_key],
            set_={k: v for k, v in values.items() if k != "signal_key"},
        )
    )
    return get_signal(conn, signal_id)


CASE_TRIAGE_STATUSES = ("reviewing", "escalated", "dismissed")
CLOSED_CASE_STATUSES = tuple(c for c in inv.CASE_STATUSES if c.startswith("closed_"))


def set_case_state(
    conn: Connection,
    signal_keys: Iterable[str],
    *,
    status: Literal["reviewing", "escalated", "dismissed"],
    case_id: UUID,
    user_id: UUID,
    reason: str | None,
) -> None:
    """Investigations only: the triage state of the signals that follow a case (the single writer of
    ana.signal_states besides triage()). Upserts status, reason, case_id, updated_by and updated_at per signal key;
    the case id stays after the case closes, so the state says which case decided it. Any signal key is accepted
    (cartel screens and daily surveillance signals share the table). Takes the per-key locks itself (re-entrant when
    the caller already holds them), so it never interleaves with a triage. As in triage(), dismissing or escalating
    needs a reason."""
    if status not in CASE_TRIAGE_STATUSES:
        raise ValueError(f"status must be one of {CASE_TRIAGE_STATUSES}")
    text = (reason or "").strip() or None
    if status in ("dismissed", "escalated") and text is None:
        raise ValueError("a reason is required to dismiss or escalate a signal")
    keys = sorted({k for k in signal_keys if k})
    if not keys:
        return
    lock_signal_keys(conn, keys)
    st = ana.signal_states
    now = utcnow()
    stmt = insert(st).values(
        [
            {
                "signal_key": k,
                "status": status,
                "reason": text,
                "case_id": case_id,
                "updated_by": user_id,
                "updated_at": now,
            }
            for k in keys
        ]
    )
    conn.execute(
        stmt.on_conflict_do_update(
            index_elements=[st.c.signal_key],
            set_={c: stmt.excluded[c] for c in ("status", "reason", "case_id", "updated_by", "updated_at")},
        )
    )
