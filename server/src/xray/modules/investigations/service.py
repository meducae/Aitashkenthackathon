"""Cases (inv.*): creation from stored signals or by hand, membership, status transitions, notes, linked signals and the
event history. Every action writes one inv.case_events row and one audit event in the caller's transaction.

Access. A user sees a case when they are a member or hold cases.read_all; any other case is "not found". What they
may do there is what their member role allows (ROLE_RIGHTS) and their global permission grants, both: a lead or
analyst member edits and assigns, a reviewer member decides, an observer only reads (review R1). A user outside the
case with cases.read_all (a reviewer or auditor) reads and, with cases.decide, decides; their one write is the
supervisory review_comment note (review R2, lead decision of 2026-12-03). Members of the lead, analyst and reviewer
roles export. A closed case is read-only except for reopening. A decision status (escalated, closed_no_action,
closed_referred) is entered or left only with the right to decide, and every transition carries a rationale
(decisions also keep it as a decision_rationale note).

Rules kept here (deferred notes of the first build):
* at most one lead per case: making someone lead turns the previous lead into an analyst, and the lead cannot be
  removed;
* a signal is never linked to two open cases (checked under an advisory lock on its signal key), and a closed case is
  not reopened while one of its signals is in another open case;
* one data class family per case (real data, synthetic_evaluation or simulation_output), fixed by its first signal or
  evidence item and kept in inv.cases.data_class (review I2), so fictional or simulated data never sits beside real
  observations in one case, even after a linked signal's run is deleted;
* a conflict names another case only to a user who may see it (review I3);
* attachments and external documents carry the analyst's declared class, labelled as declared (review I1);
* notes are never updated or deleted: a correction is a new note that supersedes an earlier one, once.

ana.signal_states follows the case, written only through screening's set_case_state: linking sets "reviewing", escalation or referral "escalated", closing without
action "dismissed", reopening "reviewing"; case_id always names the case."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal, get_args
from uuid import UUID

from sqlalchemy import Connection, Integer, and_, case, cast, func, or_, select, text, union_all, update
from sqlalchemy.dialects.postgresql import distinct_on

from xray.contracts.investigations import (
    DECISION_STATUSES,
    TRANSITIONS,
    CaseClassCounts,
    CaseCreate,
    CaseDetail,
    CaseEventOut,
    CaseOverview,
    CasePatch,
    CaseSignalOut,
    CaseStatus,
    CaseSummary,
    EvidenceOut,
    MemberAdd,
    MemberOut,
    NoteCreate,
    NoteOut,
    StatusChange,
    UserRef,
)
from xray.core.errors import Conflict, Forbidden, NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.schemas import DATA_CLASS_LABELS_UZ, Page, Provenance
from xray.core.timeutil import tashkent_today
from xray.db.schema import ana, iam
from xray.db.schema.inv import case_events, case_members, case_signals, cases, evidence_items, notes
from xray.modules.audit import service as audit
from xray.modules.iam.permissions import permissions_for
from xray.modules.investigations import priority as case_priority
from xray.modules.screening.signals.store import (  # the single writer of ana.signal_states, and its lock
    lock_signal_keys,
    set_case_state,
)

OPEN_STATUSES = ("open", "in_review", "awaiting_evidence", "escalated")
CLOSED_STATUSES = ("closed_no_action", "closed_referred")
SIGNAL_STATE: dict[str, Literal["reviewing", "escalated", "dismissed"]] = {
    "open": "reviewing",
    "in_review": "reviewing",
    "awaiting_evidence": "reviewing",
    "escalated": "escalated",
    "closed_referred": "escalated",
    "closed_no_action": "dismissed",
}
ROLE_NEEDS = {
    "lead": "cases.edit",
    "analyst": "cases.edit",
    "reviewer": "cases.decide",
    "observer": "cases.read",
}
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


@dataclass(frozen=True)
class Actor:
    user_id: UUID
    username: str
    permissions: frozenset[str]
    ip: str | None = None

    def can(self, permission: str) -> bool:
        return permission in self.permissions


@dataclass(frozen=True)
class SignalRow:
    """A stored signal (ana.signals) with its run's snapshot and method (the engine that produced it)."""

    id: UUID
    signal_key: str
    kind: str
    title: str
    dataset_id: str
    data_class: str
    product_key: str | None
    region_id: str | None
    period_start: date
    period_end: date
    priority_tier: str
    metrics: dict[str, Any]
    reliability: dict[str, Any]
    alternatives: list[Any]
    evidence_refs: Any
    snapshot_id: str
    engine: str


ISOLATED_CLASSES = frozenset({"synthetic_evaluation", "simulation_output"})


def family(data_class: str) -> str:
    """synthetic_evaluation and simulation_output each stand alone; observed data and the parameters estimated from it
    (estimated_parameters) form the real-data family. Each item still carries its own class."""
    return data_class if data_class in ISOLATED_CLASSES else "real"


def check_family(existing: Iterable[str], new: Iterable[str]) -> None:
    present = set(existing)
    added = set(new)
    families = {family(c) for c in present | added}
    if len(families) > 1:
        raise UnprocessableData(
            "Bir tekshiruvda turli ma’lumot sinflari aralashmaydi: kuzatilgan ma’lumot, sintetik baholash va "
            f"modellashtirish alohida tekshiruvlarda yuritiladi (tekshiruvda: {', '.join(sorted(present)) or '—'}; "
            f"qo‘shilayotgan: {', '.join(sorted(added))}).",
            code="mixed_data_class",
            extra={"case_classes": sorted(present), "new_classes": sorted(added)},
        )


def _json(value: Any) -> Any:
    if isinstance(value, UUID | date | datetime):
        return value.isoformat() if not isinstance(value, UUID) else str(value)
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_json(v) for v in value]
    return value


def _uuid(value: str, what: str, code: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        raise NotFound(f"{what} topilmadi.", code=code) from exc


# --------------------------------------------------------------------------------------------------------- reading


def _case(conn: Connection, case_id: UUID, *, lock: bool = False) -> Any:
    stmt = select(cases).where(cases.c.id == case_id)
    if lock:
        stmt = stmt.with_for_update()
    row = conn.execute(stmt).mappings().first()
    if row is None:
        raise NotFound("Tekshiruv topilmadi.", code="case_not_found")
    return row


def _member_role(conn: Connection, case_id: UUID, user_id: UUID) -> str | None:
    return conn.execute(
        select(case_members.c.role).where(
            case_members.c.case_id == case_id, case_members.c.user_id == user_id
        )
    ).scalar_one_or_none()


# What a member's role allows on the case (review R1): the user's global permission is needed as well, so a role never
# adds a power the user lacks. An observer only reads. A user outside the case who holds cases.read_all (reviewers,
# auditors) reads and, with cases.decide, decides (review R2): the supervisor's one write is the review_comment note.
ROLE_RIGHTS: dict[str, frozenset[str]] = {
    "lead": frozenset({"edit", "assign", "export"}),
    "analyst": frozenset({"edit", "assign", "export"}),
    "reviewer": frozenset({"decide", "export"}),
    "observer": frozenset(),
}
READ_ALL_RIGHTS = frozenset({"decide"})
RIGHT_PERMISSION = {
    "edit": "cases.edit",
    "assign": "cases.assign",
    "decide": "cases.decide",
    "export": "cases.export",
}


def rights(conn: Connection, row: Any, actor: Actor) -> set[str]:
    """What the actor may do on this case: read, edit, assign, decide, export. A member gets what their role allows
    (ROLE_RIGHTS); cases.read_all adds READ_ALL_RIGHTS, so making a supervisor an observer never takes their review
    away. Each right also needs its global permission; a closed case allows no edit or assignment."""
    role = _member_role(conn, row["id"], actor.user_id)
    read_all = actor.can("cases.read_all")
    if role is None and not read_all:
        return set()
    allowed = ROLE_RIGHTS.get(role, frozenset()) if role is not None else frozenset()
    if read_all:
        allowed = allowed | READ_ALL_RIGHTS
    closed = row["status"] in CLOSED_STATUSES
    out = {"read"}
    for right in allowed:
        if actor.can(RIGHT_PERMISSION[right]) and not (closed and right in ("edit", "assign")):
            out.add(right)
    return out


def allowed_transitions(status: str, granted: set[str]) -> list[CaseStatus]:
    out: list[CaseStatus] = []
    for to in TRANSITIONS.get(status, ()):
        decision = to in DECISION_STATUSES or status in DECISION_STATUSES
        if ("decide" if decision else "edit") in granted:
            out.append(to)  # type: ignore[arg-type]  # TRANSITIONS holds CaseStatus values as str
    return out


def _accessible(
    conn: Connection, case_id: UUID, actor: Actor, need: str | None = None, *, lock: bool = False
) -> Any:
    row = _case(conn, case_id, lock=lock)
    granted = rights(conn, row, actor)
    if not granted:
        raise NotFound("Tekshiruv topilmadi.", code="case_not_found")
    if need is not None and need not in granted:
        if row["status"] in CLOSED_STATUSES and need in ("edit", "assign"):
            raise Conflict("Yopilgan tekshiruv faqat o‘qiladi; avval uni qayta oching.", code="case_closed")
        raise Forbidden("Bu amal uchun ruxsat yo‘q.", code="case_permission")
    return row


def _users(conn: Connection, ids: Iterable[UUID | None]) -> dict[UUID, UserRef]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    rows = conn.execute(
        select(iam.users.c.id, iam.users.c.username, iam.users.c.display_name).where(
            iam.users.c.id.in_(wanted)
        )
    ).all()
    return {r.id: UserRef(id=str(r.id), username=r.username, display_name=r.display_name) for r in rows}


def _unknown_user(user_id: UUID) -> UserRef:
    return UserRef(id=str(user_id), username="?", display_name="?")


def case_classes(conn: Connection, case_id: UUID) -> set[str]:
    """The class fixed at creation and every data class among the case's linked signals and evidence."""
    s = (
        select(ana.signals.c.provenance.label("c"))
        .select_from(case_signals.join(ana.signals, ana.signals.c.id == case_signals.c.signal_id))
        .where(case_signals.c.case_id == case_id)
    )
    e = select(evidence_items.c.data_class.label("c")).where(evidence_items.c.case_id == case_id)
    fixed = select(cases.c.data_class.label("c")).where(
        cases.c.id == case_id, cases.c.data_class.is_not(None)
    )
    return {r[0] for r in conn.execute(union_all(s, e, fixed))}


def load_signals(conn: Connection, ids: Iterable[UUID], *, strict: bool = True) -> list[SignalRow]:
    """The signals in the given order. strict: an unknown id is a 422 (input); otherwise it is skipped (read paths:
    a linked signal disappears only if an operator deletes its run, and the case must still open)."""
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        return []
    s, r = ana.signals.c, ana.screening_runs.c
    rows = conn.execute(
        select(
            s.id,
            s.signal_key,
            s.kind,
            s.title,
            s.dataset_id,
            s.provenance,
            s.product_key,
            s.region_id,
            s.period_start,
            s.period_end,
            s.priority_tier,
            s.metrics,
            s.reliability,
            s.alternatives,
            s.evidence_refs,
            r.snapshot_id,
            r.method_id,
        )
        .select_from(ana.signals.join(ana.screening_runs, r.id == s.run_id))
        .where(s.id.in_(wanted))
    ).all()
    found = {
        row.id: SignalRow(
            id=row.id,
            signal_key=row.signal_key,
            kind=row.kind,
            title=row.title,
            dataset_id=row.dataset_id,
            data_class=row.provenance,
            product_key=row.product_key,
            region_id=row.region_id,
            period_start=row.period_start,
            period_end=row.period_end,
            priority_tier=row.priority_tier,
            metrics=dict(row.metrics or {}),
            reliability=dict(row.reliability or {}),
            alternatives=list(row.alternatives or []),
            evidence_refs=row.evidence_refs,
            snapshot_id=row.snapshot_id,
            engine=row.method_id,
        )
        for row in rows
    }
    missing = [str(i) for i in wanted if i not in found]
    if not strict:
        return [found[i] for i in wanted if i in found]
    if missing:
        raise UnprocessableData(
            f"Signal topilmadi: {', '.join(missing)}.", code="unknown_signal", extra={"signal_ids": missing}
        )
    return [found[i] for i in wanted]


def linked_signals(conn: Connection, case_id: UUID) -> list[SignalRow]:
    ids = conn.execute(
        select(case_signals.c.signal_id)
        .where(case_signals.c.case_id == case_id)
        .order_by(case_signals.c.linked_at)
    ).scalars()
    return load_signals(conn, list(ids), strict=False)


def _signals_by_case(conn: Connection, case_ids: list[UUID]) -> dict[UUID, list[SignalRow]]:
    links = conn.execute(
        select(case_signals.c.case_id, case_signals.c.signal_id)
        .where(case_signals.c.case_id.in_(case_ids))
        .order_by(case_signals.c.linked_at)
    ).all()
    rows = {s.id: s for s in load_signals(conn, [link.signal_id for link in links], strict=False)}
    out: dict[UUID, list[SignalRow]] = {i: [] for i in case_ids}
    for link in links:
        if link.signal_id in rows:
            out[link.case_id].append(rows[link.signal_id])
    return out


def _price_type(metrics: dict[str, Any]) -> str | None:
    value = metrics.get("price_type")
    return str(value) if value else None


def _subject(entities: Any) -> str | None:
    """The entity a signal is about: its single "subject" entity (group screens have none)."""
    subjects = [
        e.get("entity_id") for e in entities or [] if isinstance(e, dict) and e.get("role") == "subject"
    ]
    return str(subjects[0]) if len(subjects) == 1 and subjects[0] else None


# --------------------------------------------------------------------------------------------------------- events


def record_event(conn: Connection, case_id: UUID, actor: Actor, type_: str, data: dict[str, Any]) -> None:
    payload = _json(data)
    conn.execute(
        case_events.insert().values(case_id=case_id, actor_id=actor.user_id, type=type_, data=payload)
    )
    conn.execute(cases.update().where(cases.c.id == case_id).values(updated_at=func.now()))
    audit.record(
        conn,
        action=f"case.{type_}",
        actor_id=str(actor.user_id),
        actor_username=actor.username,
        ip=actor.ip,
        resource_type="case",
        resource_id=str(case_id),
        details=payload,
    )


def pin_class(conn: Connection, case_id: UUID, data_class: str) -> None:
    """A case created without a data class takes the class of its first linked signal or evidence item (review I2):
    the family then no longer depends on the linked signal's run surviving. Callers hold the case-row lock (or created
    the row in this transaction) and have checked the family."""
    conn.execute(
        update(cases).where(cases.c.id == case_id, cases.c.data_class.is_(None)).values(data_class=data_class)
    )


def _open_case_of(
    conn: Connection, keys: Iterable[str], other_than: UUID | None
) -> dict[str, tuple[UUID, str]]:
    """signal_key -> (id, number) of another open case that holds it."""
    wanted = list(set(keys))
    if not wanted:
        return {}
    cond: list[Any] = [case_signals.c.signal_key.in_(wanted), cases.c.status.in_(OPEN_STATUSES)]
    if other_than is not None:
        cond.append(cases.c.id != other_than)
    rows = conn.execute(
        select(case_signals.c.signal_key, cases.c.id, cases.c.number)
        .select_from(case_signals.join(cases, cases.c.id == case_signals.c.case_id))
        .where(and_(*cond))
    ).all()
    return {r.signal_key: (r.id, r.number) for r in rows}


def _visible_numbers(conn: Connection, actor: Actor, taken: dict[str, tuple[UUID, str]]) -> list[str]:
    """The numbers of those other cases that the actor may see (a member, or cases.read_all); a conflict message never
    names a case the actor cannot open (review I3)."""
    return sorted(
        {
            number
            for case_id, number in taken.values()
            if actor.can("cases.read_all") or _member_role(conn, case_id, actor.user_id) is not None
        }
    )


def _attach_signals(conn: Connection, case_id: UUID, actor: Actor, signals: list[SignalRow]) -> None:
    keys = [s.signal_key for s in signals]
    if len(set(keys)) != len(keys):
        raise UnprocessableData("Bir signal ikki marta berilgan.", code="duplicate_signal")
    lock_signal_keys(conn, keys)
    taken = _open_case_of(conn, keys, case_id)
    if taken:
        shown = _visible_numbers(conn, actor, taken)
        raise Conflict(
            f"Signal allaqachon ochiq tekshiruvda: {', '.join(shown)}."
            if shown
            else "Signal boshqa ochiq tekshiruvda.",
            code="signal_in_open_case",
            extra={"case_numbers": shown},
        )
    already = set(
        conn.execute(
            select(case_signals.c.signal_key).where(
                case_signals.c.case_id == case_id, case_signals.c.signal_key.in_(keys)
            )
        ).scalars()
    )
    if already:
        raise Conflict("Signal bu tekshiruvga allaqachon bog‘langan.", code="signal_already_linked")
    check_family(case_classes(conn, case_id), [s.data_class for s in signals])
    if signals:
        pin_class(conn, case_id, signals[0].data_class)
    for s in signals:
        conn.execute(
            case_signals.insert().values(
                case_id=case_id,
                signal_key=s.signal_key,
                signal_id=s.id,
                snapshot_id=s.snapshot_id,
                linked_by=actor.user_id,
            )
        )
    set_case_state(conn, keys, status="reviewing", case_id=case_id, user_id=actor.user_id, reason=None)


# --------------------------------------------------------------------------------------------------------- writes


def _next_number(conn: Connection) -> str:
    conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('inv.case_number', 716))"))
    prefix = f"TK-{tashkent_today().year}-"
    last = conn.execute(
        select(func.max(cast(func.split_part(cases.c.number, "-", 3), Integer))).where(
            cases.c.number.like(f"{prefix}%")
        )
    ).scalar()
    return f"{prefix}{(last or 0) + 1:04d}"


def _single(values: Iterable[Any]) -> Any:
    distinct = {v for v in values if v is not None}
    return next(iter(distinct)) if len(distinct) == 1 else None


def create_case(conn: Connection, actor: Actor, body: CaseCreate, *, demo: bool = False) -> UUID:
    """The creator becomes the lead. Without explicit scope, the case takes the dataset, product, region and period
    its signals share. `demo` (decision 53) is passed only by seed_demo_cases; CaseCreate cannot carry it."""
    signal_ids = [_uuid(i, "Signal", "unknown_signal") for i in body.signal_ids]
    signals = load_signals(conn, signal_ids)
    check_family([body.data_class] if body.data_class else [], [s.data_class for s in signals])
    # None: the assessed tier of the linked signals, or medium for a manual case (the analyst may change it later)
    chosen = body.priority or case_priority.assess(signals).tier or "medium"
    case_id = uuid7()
    conn.execute(
        cases.insert().values(
            id=case_id,
            number=_next_number(conn),
            title=body.title,
            summary=body.summary,
            status="open",
            priority=chosen,
            dataset_id=body.dataset_id or _single(s.dataset_id for s in signals),
            product_key=body.product_key or _single(s.product_key for s in signals),
            region_id=body.region_id or _single(s.region_id for s in signals),
            period_start=body.period_start or (min(s.period_start for s in signals) if signals else None),
            period_end=body.period_end or (max(s.period_end for s in signals) if signals else None),
            data_class=body.data_class,
            entity_ids=list(dict.fromkeys(body.entity_ids)),
            market_id=body.market_id,
            demo=demo,
            created_by=actor.user_id,
        )
    )
    conn.execute(
        case_members.insert().values(
            case_id=case_id, user_id=actor.user_id, role="lead", added_by=actor.user_id
        )
    )
    _attach_signals(conn, case_id, actor, signals)
    record_event(
        conn,
        case_id,
        actor,
        "created",
        {
            "title": body.title,
            "signal_ids": [str(s.id) for s in signals],
            "priority": chosen,
            "priority_source": "analyst" if body.priority else "assessed",
            "data_class": body.data_class,
            "entity_ids": list(dict.fromkeys(body.entity_ids)),
            "market_id": body.market_id,
            **({"demo": True} if demo else {}),
        },
    )
    return case_id


DEMO_DATASET = (
    "uzex_registry_sample"  # the organizer's registry: fictional exchange deals, synthetic_evaluation
)
DEMO_CLASS = "synthetic_evaluation"
DEMO_SIGNALS_PER_CASE = 5
DEMO_SUMMARY = (
    "Namuna ma’lumot. Tashkilotchining sintetik birja bitimlari namunasi (sintetik baholash ma’lumoti, sotuvchilar "
    "kod bilan) bo‘yicha kuzatuv signallaridan avtomatik tuzilgan namunaviy tekshiruv. Narxlar birja bitimlari "
    "narxi, chakana narx emas. Signal — tahlil uchun yo‘nalish, qoidabuzarlik isboti emas."
)


def seed_demo_cases(
    conn: Connection, actor: Actor, *, dataset_id: str = DEMO_DATASET, count: int = 2
) -> list[UUID]:
    """Decision 53: up to `count` sample cases from the latest surveillance run of the synthetic registry sample on
    the current snapshot, one per subject (the product and entity of its highest-priority signal), each with that
    subject's signals of the run (at most DEMO_SIGNALS_PER_CASE, data-quality signals left out, none already in an
    open case). Class synthetic_evaluation, fixed on the case; marked demo. Idempotent: nothing is created while the
    dataset has a demo case, open or closed."""
    from xray.modules.surveillance.rules import METHOD_ID  # the method id of surveillance runs

    if conn.execute(
        select(cases.c.id).where(cases.c.demo, cases.c.dataset_id == dataset_id).limit(1)
    ).first():
        return []
    run_id = conn.execute(
        select(ana.screening_runs.c.id)
        .join(ana.snapshots, ana.snapshots.c.id == ana.screening_runs.c.snapshot_id)
        .where(
            ana.snapshots.c.is_current,
            ana.screening_runs.c.dataset_id == dataset_id,
            ana.screening_runs.c.method_id == METHOD_ID,
            ana.screening_runs.c.status == "succeeded",
        )
        .order_by(ana.screening_runs.c.created_at.desc())
        .limit(1)
    ).scalar()
    if run_id is None:
        raise NotFound(
            f"Joriy snapshotda {dataset_id} uchun kuzatuv natijasi yo‘q: avval "
            f"`xray surveillance run --dataset {dataset_id} --wait`.",
            code="no_surveillance_run",
        )
    taken = (
        select(case_signals.c.signal_key)
        .join(cases, cases.c.id == case_signals.c.case_id)
        .where(cases.c.status.notin_(CLOSED_STATUSES))
    )
    rows = conn.execute(
        select(ana.signals.c.id, ana.signals.c.product_key, ana.signals.c.entities, ana.signals.c.title)
        .where(
            ana.signals.c.run_id == run_id,
            ana.signals.c.provenance == DEMO_CLASS,
            ana.signals.c.kind != "insufficient_data",
            ana.signals.c.signal_key.notin_(taken),
        )
        .order_by(ana.signals.c.priority_rank, ana.signals.c.id)
    ).all()
    subjects: dict[tuple[str | None, str | None], list[Any]] = {}
    for r in rows:
        entity = (r.entities or [{}])[0].get("entity_id")
        group = subjects.setdefault((r.product_key, entity), [])
        if len(group) < DEMO_SIGNALS_PER_CASE:
            group.append(r)
    created: list[UUID] = []
    for group in list(subjects.values())[:count]:
        body = CaseCreate(
            title=f"Namuna: {group[0].title}"[:200],
            summary=DEMO_SUMMARY,
            signal_ids=[str(r.id) for r in group],
            data_class=Provenance.synthetic_evaluation,
        )
        created.append(create_case(conn, actor, body, demo=True))
    return created


def patch_case(conn: Connection, actor: Actor, case_id: UUID, body: CasePatch) -> None:
    row = _accessible(conn, case_id, actor, "edit", lock=True)
    changes = {k: v for k, v in body.model_dump(exclude_none=True).items() if row[k] != v}
    if not changes:
        return
    conn.execute(cases.update().where(cases.c.id == case_id).values(**changes))
    record_event(conn, case_id, actor, "updated", {k: {"from": row[k], "to": v} for k, v in changes.items()})


def change_status(conn: Connection, actor: Actor, case_id: UUID, body: StatusChange) -> None:
    row = _case(conn, case_id, lock=True)
    granted = rights(conn, row, actor)
    if not granted:
        raise NotFound("Tekshiruv topilmadi.", code="case_not_found")
    current = row["status"]
    if body.to not in TRANSITIONS.get(current, ()):
        raise Conflict(
            f"Holat o‘zgarishi mumkin emas: {current} → {body.to}.",
            code="invalid_transition",
            extra={"allowed": list(TRANSITIONS.get(current, ()))},
        )
    if body.to not in allowed_transitions(current, granted):
        raise Forbidden(
            "Yakuniy qaror holatlariga (yuqoriga uzatish, yopish) kirish va ulardan chiqish uchun cases.decide "
            "ruxsati kerak.",
            code="decision_permission",
        )
    keys = [s.signal_key for s in linked_signals(conn, case_id)]
    if current in CLOSED_STATUSES:  # reopening
        lock_signal_keys(conn, keys)
        taken = _open_case_of(conn, keys, case_id)
        if taken:
            shown = _visible_numbers(conn, actor, taken)
            raise Conflict(
                "Tekshiruvni qayta ochib bo‘lmaydi: uning signali boshqa ochiq tekshiruvda"
                + (f" ({', '.join(shown)})." if shown else "."),
                code="signal_in_open_case",
                extra={"case_numbers": shown},
            )
    closing = body.to in CLOSED_STATUSES
    values: dict[str, Any] = {"status": body.to}
    if closing:
        values |= {"closed_at": func.now(), "outcome_rationale": body.rationale}
    elif current in CLOSED_STATUSES:
        values |= {"closed_at": None, "outcome_rationale": None}
    conn.execute(cases.update().where(cases.c.id == case_id).values(**values))
    note_id = None
    if body.to in DECISION_STATUSES or current in DECISION_STATUSES:
        note_id = uuid7()
        conn.execute(
            notes.insert().values(
                id=note_id,
                case_id=case_id,
                kind="decision_rationale",
                body=body.rationale,
                created_by=actor.user_id,
            )
        )
    set_case_state(
        conn,
        keys,
        status=SIGNAL_STATE[body.to],
        case_id=case_id,
        user_id=actor.user_id,
        reason=body.rationale,
    )
    record_event(
        conn,
        case_id,
        actor,
        "status_changed",
        {"from": current, "to": body.to, "rationale": body.rationale, "note_id": note_id},
    )


def add_member(conn: Connection, actor: Actor, case_id: UUID, body: MemberAdd) -> None:
    _accessible(conn, case_id, actor, "assign", lock=True)
    user_id = _uuid(body.user_id, "Foydalanuvchi", "unknown_user")
    user = conn.execute(
        select(iam.users.c.id, iam.users.c.is_active).where(iam.users.c.id == user_id)
    ).first()
    if user is None or not user.is_active:
        raise UnprocessableData("Foydalanuvchi topilmadi yoki faol emas.", code="unknown_user")
    roles = conn.execute(
        select(iam.user_roles.c.role_code).where(iam.user_roles.c.user_id == user_id)
    ).scalars()
    need = ROLE_NEEDS[body.role]
    if need not in permissions_for(set(roles)):
        raise UnprocessableData(
            f"Bu foydalanuvchiga «{body.role}» vazifasini berib bo‘lmaydi: {need} ruxsati yo‘q.",
            code="member_lacks_permission",
            extra={"required_permission": need},
        )
    previous = _member_role(conn, case_id, user_id)
    if previous == body.role:
        return
    if previous == "lead":
        raise Conflict("Rahbar vazifasini boshqa a’zoga berish orqali o‘zgartiring.", code="lead_required")
    data: dict[str, Any] = {"user_id": user_id, "role": body.role, "previous_role": previous}
    if body.role == "lead":
        old_lead = conn.execute(
            select(case_members.c.user_id).where(
                case_members.c.case_id == case_id, case_members.c.role == "lead"
            )
        ).scalar_one_or_none()
        if old_lead is not None:
            conn.execute(
                case_members.update()
                .where(case_members.c.case_id == case_id, case_members.c.user_id == old_lead)
                .values(role="analyst")
            )
            data["previous_lead"] = old_lead
    if previous is None:
        conn.execute(
            case_members.insert().values(
                case_id=case_id, user_id=user_id, role=body.role, added_by=actor.user_id
            )
        )
    else:
        conn.execute(
            case_members.update()
            .where(case_members.c.case_id == case_id, case_members.c.user_id == user_id)
            .values(role=body.role)
        )
    record_event(conn, case_id, actor, "member_set", data)


def remove_member(conn: Connection, actor: Actor, case_id: UUID, user_id_text: str) -> None:
    _accessible(conn, case_id, actor, "assign", lock=True)
    user_id = _uuid(user_id_text, "A’zo", "unknown_member")
    role = _member_role(conn, case_id, user_id)
    if role is None:
        raise NotFound("A’zo topilmadi.", code="unknown_member")
    if role == "lead":
        raise Conflict(
            "Rahbarni olib tashlashdan oldin rahbarlikni boshqa a’zoga bering.", code="lead_required"
        )
    conn.execute(
        case_members.delete().where(case_members.c.case_id == case_id, case_members.c.user_id == user_id)
    )
    record_event(conn, case_id, actor, "member_removed", {"user_id": user_id, "role": role})


def add_note(conn: Connection, actor: Actor, case_id: UUID, body: NoteCreate) -> UUID:
    # a supervisory note needs the right to decide (a reviewer outside the case has no edit right, review R2)
    row = _accessible(conn, case_id, actor, "decide" if body.kind == "review_comment" else "edit", lock=True)
    if row["status"] in CLOSED_STATUSES:
        raise Conflict("Yopilgan tekshiruv faqat o‘qiladi; avval uni qayta oching.", code="case_closed")
    if body.kind == "decision_rationale":
        raise UnprocessableData(
            "Qaror asosi holat o‘zgarishi bilan birga yoziladi.", code="decision_rationale_via_status"
        )
    if body.kind == "review_comment" and not actor.can("cases.decide"):
        raise Forbidden("Nazorat izohini nazoratchi yozadi (cases.decide).", code="case_permission")
    if body.kind != "alternative_explanation" and (body.factor or body.factor_status):
        raise UnprocessableData(
            "Omil va uning holati faqat muqobil izohda beriladi.", code="factor_outside_alternative"
        )
    if body.kind == "alternative_explanation" and not (body.factor and body.factor_status):
        raise UnprocessableData("Muqobil izohda omil va uning holati kerak.", code="factor_required")
    supersedes = None
    if body.supersedes_id is not None:
        supersedes = _uuid(body.supersedes_id, "Izoh", "unknown_note")
        prior = conn.execute(
            select(notes.c.case_id, notes.c.kind, notes.c.created_by).where(notes.c.id == supersedes)
        ).first()
        if prior is None or prior.case_id != case_id:
            raise NotFound("Almashtiriladigan izoh topilmadi.", code="unknown_note")
        if prior.kind != body.kind:
            raise UnprocessableData("Tuzatish asl izoh turini saqlaydi.", code="note_kind_changed")
        if prior.kind == "decision_rationale":
            raise UnprocessableData(
                "Qaror asosi tuzatilmaydi; yangi qaror bilan yoziladi.", code="decision_rationale_final"
            )
        lead = _member_role(conn, case_id, actor.user_id) == "lead"
        if prior.created_by != actor.user_id and not lead:
            raise Forbidden("Izohni muallifi yoki tekshiruv rahbari tuzatadi.", code="case_permission")
        replaced = conn.execute(select(notes.c.id).where(notes.c.supersedes_id == supersedes)).first()
        if replaced is not None:
            raise Conflict(
                "Bu izoh allaqachon tuzatilgan; oxirgi tahririni tuzating.", code="note_already_superseded"
            )
    note_id = uuid7()
    conn.execute(
        notes.insert().values(
            id=note_id,
            case_id=case_id,
            kind=body.kind,
            body=body.body,
            factor=body.factor,
            factor_status=body.factor_status,
            supersedes_id=supersedes,
            created_by=actor.user_id,
        )
    )
    record_event(
        conn,
        case_id,
        actor,
        "note_added",
        {"note_id": note_id, "kind": body.kind, "supersedes_id": supersedes, "factor": body.factor},
    )
    return note_id


def link_signal(conn: Connection, actor: Actor, case_id: UUID, signal_id_text: str) -> None:
    _accessible(conn, case_id, actor, "edit", lock=True)
    [signal] = load_signals(conn, [_uuid(signal_id_text, "Signal", "unknown_signal")])
    _attach_signals(conn, case_id, actor, [signal])
    record_event(
        conn, case_id, actor, "signal_linked", {"signal_id": signal.id, "signal_key": signal.signal_key}
    )


# --------------------------------------------------------------------------------------------------------- views


def _summaries(
    conn: Connection, rows: list[Any], signal_keys: list[str] | None = None
) -> dict[UUID, dict[str, Any]]:
    ids = [r["id"] for r in rows]
    if not ids:
        return {}
    matched: dict[UUID, list[str]] = {}
    if signal_keys:
        for case_id, key in conn.execute(
            select(case_signals.c.case_id, case_signals.c.signal_key)
            .where(case_signals.c.case_id.in_(ids), case_signals.c.signal_key.in_(signal_keys))
            .order_by(case_signals.c.case_id, case_signals.c.signal_key)
        ):
            matched.setdefault(case_id, []).append(key)
    leads = dict(
        conn.execute(
            select(case_members.c.case_id, case_members.c.user_id).where(
                case_members.c.case_id.in_(ids), case_members.c.role == "lead"
            )
        ).all()
    )
    n_signals: dict[UUID, int] = dict(
        conn.execute(
            select(case_signals.c.case_id, func.count())
            .where(case_signals.c.case_id.in_(ids))
            .group_by(case_signals.c.case_id)
        ).all()
    )
    n_evidence: dict[UUID, int] = dict(
        conn.execute(
            select(evidence_items.c.case_id, func.count())
            .where(evidence_items.c.case_id.in_(ids))
            .group_by(evidence_items.c.case_id)
        ).all()
    )
    users = _users(conn, leads.values())
    linked = _signals_by_case(conn, ids)
    return {
        i: {
            "lead": users.get(leads[i]) if i in leads else None,
            "signal_count": int(n_signals.get(i, 0)),
            "evidence_count": int(n_evidence.get(i, 0)),
            "priority_assessment": case_priority.assess(linked[i]),
            "matched_signal_keys": matched.get(i, []),
        }
        for i in ids
    }


def _summary(row: Any, extra: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "number": row["number"],
        "title": row["title"],
        "status": row["status"],
        "priority": row["priority"],
        "product_key": row["product_key"],
        "region_id": row["region_id"],
        "entity_ids": list(row["entity_ids"] or []),
        "market_id": row["market_id"],
        "demo": row["demo"],
        "updated_at": row["updated_at"],
        "created_at": row["created_at"],
        **extra,
    }


def list_cases(
    conn: Connection,
    actor: Actor,
    *,
    status: list[str],
    priority: list[str],
    assignee: str | None,
    q: str | None,
    limit: int,
    offset: int,
    signal_keys: list[str] | None = None,
) -> Page[CaseSummary]:
    """The queue: open cases first by priority, then the most recently changed. assignee is a user id or "me" (the
    case lead). signal_keys: only cases linked to one of these signals (inv.case_signals; a signal is in at most one
    open case, and may be in several closed ones)."""
    c = cases.c
    cond: list[Any] = []
    if not actor.can("cases.read_all"):
        cond.append(c.id.in_(select(case_members.c.case_id).where(case_members.c.user_id == actor.user_id)))
    if status:
        cond.append(c.status.in_(status))
    if priority:
        cond.append(c.priority.in_(priority))
    if assignee:
        lead_id = actor.user_id if assignee == "me" else _uuid(assignee, "Foydalanuvchi", "unknown_user")
        cond.append(
            c.id.in_(
                select(case_members.c.case_id).where(
                    case_members.c.user_id == lead_id, case_members.c.role == "lead"
                )
            )
        )
    if signal_keys:
        cond.append(
            c.id.in_(select(case_signals.c.case_id).where(case_signals.c.signal_key.in_(signal_keys)))
        )
    if q:
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        cond.append(or_(c.title.ilike(pattern, escape="\\"), c.number.ilike(pattern, escape="\\")))
    where = and_(*cond) if cond else and_(True)
    total = conn.execute(select(func.count()).select_from(cases).where(where)).scalar_one()
    open_first = case((c.status.in_(CLOSED_STATUSES), 1), else_=0)
    rank = case(*((c.priority == p, n) for p, n in PRIORITY_ORDER.items()), else_=9)
    rows = list(
        conn.execute(
            select(cases)
            .where(where)
            .order_by(open_first, rank, c.updated_at.desc(), c.id.desc())
            .limit(limit)
            .offset(offset)
        ).mappings()
    )
    extra = _summaries(conn, rows, signal_keys)
    return Page[CaseSummary](
        items=[CaseSummary(**_summary(r, extra[r["id"]])) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


NO_CLASS_LABEL = "Ma’lumot bog‘lanmagan"


def overview(conn: Connection, actor: Actor) -> CaseOverview:
    """The command center's case counts (GET /cases/overview) over the cases the actor may see, by data class and
    status. A case counts under the class kept on it; an older case without one under its earliest linked signal or
    evidence item's class; a case with no data under None. Classes are never summed together; a case holds one
    family, so its other classes, if any, are of the same family as the one it counts under."""
    c = cases.c
    visible: list[Any] = []
    if not actor.can("cases.read_all"):
        visible.append(
            c.id.in_(select(case_members.c.case_id).where(case_members.c.user_id == actor.user_id))
        )
    items = union_all(
        select(
            case_signals.c.case_id.label("case_id"),
            ana.signals.c.provenance.label("c"),
            case_signals.c.linked_at.label("at"),
        ).select_from(case_signals.join(ana.signals, ana.signals.c.id == case_signals.c.signal_id)),
        select(evidence_items.c.case_id, evidence_items.c.data_class, evidence_items.c.created_at),
    ).subquery()
    first = (
        select(items.c.case_id, items.c.c)
        .ext(distinct_on(items.c.case_id))
        .order_by(items.c.case_id, items.c.at)
        .subquery()
    )
    klass = func.coalesce(c.data_class, first.c.c)
    counts: dict[str | None, dict[str, int]] = {}
    for data_class, status, n in conn.execute(
        select(klass, c.status, func.count())
        .select_from(cases.outerjoin(first, first.c.case_id == c.id))
        .where(and_(True, *visible))
        .group_by(klass, c.status)
    ):
        counts.setdefault(data_class, {})[status] = n
    order = [p.value for p in Provenance]
    out = []
    for data_class in sorted(counts, key=lambda k: order.index(k) if k in order else len(order)):
        by_status = {s: counts[data_class].get(s, 0) for s in get_args(CaseStatus)}
        out.append(
            CaseClassCounts(
                data_class=Provenance(data_class) if data_class else None,
                data_class_label=DATA_CLASS_LABELS_UZ.get(data_class, data_class)
                if data_class
                else NO_CLASS_LABEL,
                by_status=by_status,
                open=sum(by_status[s] for s in OPEN_STATUSES),
                total=sum(by_status.values()),
            )
        )
    return CaseOverview(scope="all" if actor.can("cases.read_all") else "member", classes=out)


def detail(conn: Connection, actor: Actor, case_id: UUID) -> CaseDetail:
    row = _case(conn, case_id)
    granted = rights(conn, row, actor)
    if not granted:
        raise NotFound("Tekshiruv topilmadi.", code="case_not_found")
    members = conn.execute(
        select(case_members).where(case_members.c.case_id == case_id).order_by(case_members.c.added_at)
    ).all()
    links = conn.execute(
        select(case_signals).where(case_signals.c.case_id == case_id).order_by(case_signals.c.linked_at)
    ).all()
    stored = {s.id: s for s in load_signals(conn, [link.signal_id for link in links], strict=False)}
    entities = dict(
        conn.execute(
            select(ana.signals.c.id, ana.signals.c.entities).where(ana.signals.c.id.in_(list(stored)))
        ).all()
    )
    evidence = evidence_list(conn, case_id)
    note_rows = conn.execute(
        select(notes).where(notes.c.case_id == case_id).order_by(notes.c.created_at, notes.c.id)
    ).all()
    users = _users(conn, [m.user_id for m in members] + [n.created_by for n in note_rows])
    extra = _summaries(conn, [row])[case_id]
    return CaseDetail(
        **_summary(row, extra),
        summary=row["summary"],
        dataset_id=row["dataset_id"],
        period_start=row["period_start"],
        period_end=row["period_end"],
        outcome_rationale=row["outcome_rationale"],
        closed_at=row["closed_at"],
        members=[
            MemberOut(user=users.get(m.user_id) or _unknown_user(m.user_id), role=m.role, added_at=m.added_at)
            for m in members
        ],
        signals=[
            CaseSignalOut(
                signal_key=link.signal_key,
                signal_id=str(link.signal_id),
                snapshot_id=link.snapshot_id,
                title=s.title,
                kind=s.kind,
                linked_at=link.linked_at,
                data_class=s.data_class,
                dataset_id=s.dataset_id,
                engine=s.engine,
                priority_tier=s.priority_tier,
                product_key=s.product_key,
                entity_id=_subject(entities.get(s.id)),
                price_type=_price_type(s.metrics),
                period_start=s.period_start,
                period_end=s.period_end,
            )
            for link in links
            if (s := stored.get(link.signal_id)) is not None
        ],
        data_classes=sorted(case_classes(conn, case_id)),
        evidence=evidence,
        notes=[_note(n, users) for n in note_rows],
        allowed_transitions=allowed_transitions(row["status"], granted),
        permissions=sorted(granted - {"read"}),
    )


def _note(n: Any, users: dict[UUID, UserRef]) -> NoteOut:
    return NoteOut(
        id=str(n.id),
        kind=n.kind,
        body=n.body,
        factor=n.factor,
        factor_status=n.factor_status,
        supersedes_id=str(n.supersedes_id) if n.supersedes_id else None,
        created_by=users.get(n.created_by) or _unknown_user(n.created_by),
        created_at=n.created_at,
    )


def note(conn: Connection, note_id: UUID) -> NoteOut:
    n = conn.execute(select(notes).where(notes.c.id == note_id)).one()
    return _note(n, _users(conn, [n.created_by]))


def evidence_out(row: Any, users: dict[UUID, UserRef]) -> EvidenceOut:
    return EvidenceOut(
        id=str(row.id),
        kind=row.kind,
        data_class=row.data_class,
        title=row.title,
        description=row.description,
        content_sha256=row.content_sha256,
        snapshot_id=row.snapshot_id,
        media_type=row.media_type,
        created_by=users.get(row.created_by) or _unknown_user(row.created_by),
        created_at=row.created_at,
    )


def evidence_list(conn: Connection, case_id: UUID) -> list[EvidenceOut]:
    e = evidence_items.c
    rows = conn.execute(
        select(
            e.id,
            e.kind,
            e.data_class,
            e.title,
            e.description,
            e.content_sha256,
            e.snapshot_id,
            e.media_type,
            e.created_by,
            e.created_at,
        )
        .where(e.case_id == case_id)
        .order_by(e.created_at, e.id)
    ).all()
    users = _users(conn, [r.created_by for r in rows])
    return [evidence_out(r, users) for r in rows]


def events(conn: Connection, actor: Actor, case_id: UUID) -> list[CaseEventOut]:
    _accessible(conn, case_id, actor)
    rows = conn.execute(
        select(case_events)
        .where(case_events.c.case_id == case_id)
        .order_by(case_events.c.at, case_events.c.id)
    ).all()
    users = _users(conn, [r.actor_id for r in rows])
    return [
        CaseEventOut(
            id=r.id,
            at=r.at,
            actor=users.get(r.actor_id) if r.actor_id else None,
            type=r.type,
            data=dict(r.data),
        )
        for r in rows
    ]


def assignable_users(conn: Connection) -> list[UserRef]:
    """Active users whose roles let them read cases (the role a member can take is checked when they are added)."""
    codes = _role_codes_with("cases.read")
    rows = conn.execute(
        select(iam.users.c.id, iam.users.c.username, iam.users.c.display_name)
        .where(
            iam.users.c.is_active,
            iam.users.c.id.in_(select(iam.user_roles.c.user_id).where(iam.user_roles.c.role_code.in_(codes))),
        )
        .order_by(iam.users.c.display_name, iam.users.c.username)
    ).all()
    return [UserRef(id=str(r.id), username=r.username, display_name=r.display_name) for r in rows]


def _role_codes_with(permission: str) -> list[str]:
    from xray.modules.iam.permissions import ROLES

    return sorted(code for code, role in ROLES.items() if permission in role.permissions)
