"""The stable service API of the investigations module, for other server modules (first user: the hypothesis engine,
directive 07). The HTTP routes in router.py call the same service functions.

Rules for callers:
* investigations is the only writer of inv.*, and signal states change only through screening's set_case_state;
  other modules call these functions and never write those tables themselves;
* each function runs in the caller's transaction (the Connection passed in) and acts for an Actor; it applies the
  same permission and per-case access checks as the matching HTTP route, so a module acting for a user can do no more
  than that user could in the browser;
* refusals are the core ApiErrors with the routes' codes: Forbidden (403, permission_denied, case_permission),
  NotFound (404, case_not_found: a case the actor may not see does not exist for them), Conflict (409, e.g.
  case_closed, signal_in_open_case), UnprocessableData (422, e.g. unknown_signal, mixed_data_class,
  result_or_service, invalid_event_type);
* a case is never created implicitly: find the open case of a signal first, and create one only on an explicit
  request (create_case).

Stability: the names, parameters and return types in __all__ change only additively. Event types written by other
modules are namespaced (EXTERNAL_EVENT_PREFIXES); the module's own event types are written only by its functions."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Connection, select

from xray.contracts.investigations import (
    CaseCreate,
    CaseDetail,
    CaseEventOut,
    CaseSummary,
    EvidenceCreate,
    EvidenceOut,
    MemberAdd,
    NoteCreate,
    NoteOut,
    StatusChange,
)
from xray.core.errors import Forbidden, UnprocessableData
from xray.core.objectstore import LocalObjectStore
from xray.core.schemas import Provenance
from xray.db.schema.inv import cases as cases_table
from xray.modules.iam.service import Principal
from xray.modules.investigations import evidence, service
from xray.modules.investigations.service import CLOSED_STATUSES, Actor, case_classes, check_family, family
from xray.settings import get_settings

__all__ = [
    "EXTERNAL_EVENT_PREFIXES",
    "Actor",
    "actor_for",
    "add_attachment",
    "add_evidence",
    "add_document_evidence",
    "add_member",
    "add_note",
    "case_classes",
    "case_events",
    "cases_for_signals",
    "change_status",
    "check_family",
    "create_case",
    "family",
    "get_case",
    "job_visible",
    "link_signal",
    "open_case_for_any",
    "open_case_for_signal",
    "record_event",
    "remove_member",
    "require_case",
]

EXTERNAL_EVENT_PREFIXES = ("hypothesis.",)  # e.g. hypothesis.created, hypothesis.reviewed
MAX_EVENT_TYPE = 64
MAX_SIGNAL_KEYS = 50
MAX_DOCUMENT_ROWS = 5000
CASE_ROW_FIELDS = (
    "id",
    "number",
    "status",
    "data_class",
    "dataset_id",
    "product_key",
    "region_id",
    "period_start",
    "period_end",
    "entity_ids",
    "market_id",
    "demo",  # decision 53: a sample case (the column inv.cases.demo); xray-hypotheses reads it
)
_SHA256 = re.compile(r"[0-9a-f]{64}")
# case_classes(conn, case_id), family(data_class) and check_family(existing, new) are re-exported from service.py
# unchanged: one class family per case, refused with 422 mixed_data_class.


def actor_for(principal: Principal, ip: str | None = None) -> Actor:
    """The actor of a signed-in user (the Principal from xray.modules.iam.deps.require)."""
    return Actor(
        user_id=principal.user_id, username=principal.username, permissions=principal.permissions, ip=ip
    )


def _require(actor: Actor, permission: str) -> None:
    if not actor.can(permission):
        raise Forbidden(
            "Bu amal uchun ruxsatingiz yo‘q.", code="permission_denied", extra={"permission": permission}
        )


def require_case(
    conn: Connection, actor: Actor, case_id: UUID, need: Literal["read", "edit"], *, lock: bool = False
) -> Mapping[str, Any]:
    """The access check before another module reads or adds to a case: 403 permission_denied without cases.read or
    cases.edit, 404 case_not_found when the actor may not see the case, 409 case_closed for edit on a closed case,
    403 case_permission otherwise. lock=True holds the case row for the transaction. Returns CASE_ROW_FIELDS
    (read-only)."""
    _require(actor, "cases.read" if need == "read" else "cases.edit")
    row = service._accessible(conn, case_id, actor, need, lock=lock)
    out = {k: row[k] for k in CASE_ROW_FIELDS}
    out["entity_ids"] = list(
        out["entity_ids"] or []
    )  # a copy: the mapping is read-only, the list is the caller's
    return MappingProxyType(out)


def get_case(conn: Connection, actor: Actor, case_id: UUID) -> CaseDetail:
    """The case as GET /cases/{id} shows it to this actor (cases.read; 404 when the actor may not see it)."""
    _require(actor, "cases.read")
    return service.detail(conn, actor, case_id)


def cases_for_signals(
    conn: Connection, actor: Actor, signal_keys: Sequence[str], *, open_only: bool = False
) -> list[CaseSummary]:
    """The cases linked to any of these signal keys that the actor may see, open cases first (cases.read); each
    summary's matched_signal_keys says which of the requested keys it holds. A signal is in at most one open case
    and may be in several closed ones."""
    _require(actor, "cases.read")
    keys = list(dict.fromkeys(signal_keys))
    if not keys:
        return []
    if len(keys) > MAX_SIGNAL_KEYS:
        raise UnprocessableData(
            f"Bir so‘rovda ko‘pi bilan {MAX_SIGNAL_KEYS} ta signal kaliti.", code="too_many_signal_keys"
        )
    page = service.list_cases(
        conn, actor, status=[], priority=[], assignee=None, q=None, limit=200, offset=0, signal_keys=keys
    )
    return [c for c in page.items if not (open_only and c.status in CLOSED_STATUSES)]


def open_case_for_any(conn: Connection, actor: Actor, signal_keys: Sequence[str]) -> CaseSummary | None:
    """The first open case, among those the actor may see, that holds any of these signal keys, however many keys
    (looked up MAX_SIGNAL_KEYS at a time); None without cases.read."""
    if not actor.can("cases.read"):
        return None
    keys = list(dict.fromkeys(signal_keys))
    for i in range(0, len(keys), MAX_SIGNAL_KEYS):
        found = cases_for_signals(conn, actor, keys[i : i + MAX_SIGNAL_KEYS], open_only=True)
        if found:
            return found[0]
    return None


def open_case_for_signal(conn: Connection, actor: Actor, signal_key: str) -> CaseSummary | None:
    """The open case that holds this signal, if the actor may see it; None otherwise (then offer to open one)."""
    found = cases_for_signals(conn, actor, [signal_key], open_only=True)
    return found[0] if found else None


def create_case(conn: Connection, actor: Actor, body: CaseCreate) -> CaseDetail:
    """Open a case (cases.create); the actor becomes its lead. Signals already in an open case are refused (409)."""
    _require(actor, "cases.create")
    case_id = service.create_case(conn, actor, body)
    return service.detail(conn, actor, case_id)


def seed_demo_cases(conn: Connection, actor: Actor, count: int = 2) -> list[CaseDetail]:
    """Decision 53, for `xray investigations seed-demo`: the sample cases on the synthetic registry sample (cases.create;
    none when they exist). Not in __all__: only this module's command calls it."""
    _require(actor, "cases.create")
    return [service.detail(conn, actor, c) for c in service.seed_demo_cases(conn, actor, count=count)]


def link_signal(conn: Connection, actor: Actor, case_id: UUID, signal_id: str) -> CaseDetail:
    """Link a stored signal to the case (cases.edit and edit rights on the case)."""
    _require(actor, "cases.edit")
    service.link_signal(conn, actor, case_id, signal_id)
    return service.detail(conn, actor, case_id)


def add_evidence(
    conn: Connection, ctx: Any, actor: Actor, case_id: UUID, body: EvidenceCreate
) -> EvidenceOut:
    """Freeze evidence of any EvidenceCreate kind (cases.edit). ctx is the analytics context of the current snapshot
    (xray.warehouse.access.analytics_context), used to re-run a service or copy observations."""
    _require(actor, "cases.edit")
    return evidence.create_evidence(conn, ctx, actor, case_id, body)


def add_attachment(
    conn: Connection,
    actor: Actor,
    case_id: UUID,
    *,
    data: bytes,
    filename: str,
    title: str,
    data_class: str,
    description: str | None = None,
) -> EvidenceOut:
    """Attach a file as evidence (cases.edit), as POST /cases/{id}/attachments: the actor's edit right is checked
    before the bytes are stored, the type is sniffed from the bytes (not the name), the size is capped at
    evidence.MAX_ATTACHMENT_BYTES and the declared data class must be a Provenance and fit the case's family."""
    _require(actor, "cases.edit")
    service._accessible(conn, case_id, actor, "edit")
    if not 3 <= len(title.strip()) <= 200:
        raise UnprocessableData("Sarlavha 3–200 belgi bo‘lishi kerak.", code="title_required")
    try:
        declared = Provenance(data_class)
    except ValueError as exc:
        raise UnprocessableData(f"Ma’lumot sinfi noma’lum: {data_class}.", code="invalid_data_class") from exc
    frozen = evidence.freeze_attachment(
        LocalObjectStore(get_settings().objects_dir), data, filename or "fayl", declared.value
    )
    note = description.strip()[:4000] if description and description.strip() else None
    return evidence.add_evidence(
        conn, actor, case_id, kind="attachment", title=title.strip(), description=note, frozen=frozen
    )


def add_document_evidence(
    conn: Connection,
    actor: Actor,
    case_id: UUID,
    *,
    title: str,
    data_class: str,
    document_sha256: str,
    rows: Sequence[Mapping[str, Any]],
    file_name: str | None = None,
    description: str | None = None,
) -> EvidenceOut:
    """Freeze an analyst's record of an external document as evidence kind "external_document" (cases.edit): the
    document's sha256 (64 lowercase hex), its optional file name and the structured rows taken from it (JSON objects,
    at most MAX_DOCUMENT_ROWS), with the declared data class checked against the case's family. The document bytes
    are not stored here (use add_attachment for that); the frozen payload gets the usual content hash."""
    _require(actor, "cases.edit")
    service._accessible(conn, case_id, actor, "edit")
    if not 3 <= len(title.strip()) <= 200:
        raise UnprocessableData("Sarlavha 3–200 belgi bo‘lishi kerak.", code="title_required")
    try:
        declared = Provenance(data_class)
    except ValueError as exc:
        raise UnprocessableData(f"Ma’lumot sinfi noma’lum: {data_class}.", code="invalid_data_class") from exc
    if not _SHA256.fullmatch(document_sha256):
        raise UnprocessableData(
            "Hujjat sha256 qiymati 64 ta kichik o‘n oltilik belgi bo‘lishi kerak.",
            code="invalid_document_sha256",
        )
    if len(rows) > MAX_DOCUMENT_ROWS:
        raise UnprocessableData(
            f"Bir dalilda ko‘pi bilan {MAX_DOCUMENT_ROWS} ta qator.", code="too_many_document_rows"
        )
    if not all(isinstance(r, Mapping) for r in rows):
        raise UnprocessableData("Har bir qator JSON obyekt bo‘lishi kerak.", code="invalid_document_rows")
    frozen = evidence.Frozen(
        payload={
            "document": {"sha256": document_sha256, "file_name": file_name},
            "rows": [dict(r) for r in rows],
            "declared_data_class": declared.value,  # the analyst's declaration (evidence.DECLARED_CLASS_KINDS)
        },
        data_class=declared.value,
        snapshot_id=None,
    )
    note = description.strip()[:4000] if description and description.strip() else None
    return evidence.add_evidence(
        conn, actor, case_id, kind="external_document", title=title.strip(), description=note, frozen=frozen
    )


def job_visible(conn: Connection, actor: Actor, job: Mapping[str, Any]) -> bool:
    """Review R3, for GET /ops/jobs/{id}: whether this actor may see an investigations job's details (its result names
    a report, its hash and data classes). Only while they may read the case the job belongs to; jobs of other modules
    are not judged here (True). job: the ops.jobs row (kind, payload)."""
    if not str(job.get("kind", "")).startswith("investigations."):
        return True
    payload = job.get("payload")
    if not isinstance(payload, Mapping):  # a malformed job is shown to nobody, never a 500
        return False
    try:
        case_id = UUID(str(payload.get("case_id")))
    except ValueError:
        return False
    row = conn.execute(select(cases_table).where(cases_table.c.id == case_id)).mappings().first()
    return row is not None and "read" in service.rights(conn, row, actor)


def add_note(conn: Connection, actor: Actor, case_id: UUID, body: NoteCreate) -> NoteOut:
    """Append a note, or a correction that supersedes one earlier note once (cases.read; the service asks for the
    right to edit, or for a review_comment the right to decide)."""
    _require(actor, "cases.read")
    return service.note(conn, service.add_note(conn, actor, case_id, body))


def change_status(conn: Connection, actor: Actor, case_id: UUID, body: StatusChange) -> CaseDetail:
    """Move the case along TRANSITIONS; edit or decide rights per transition, as the route (cases.read)."""
    _require(actor, "cases.read")
    service.change_status(conn, actor, case_id, body)
    return service.detail(conn, actor, case_id)


def add_member(conn: Connection, actor: Actor, case_id: UUID, body: MemberAdd) -> CaseDetail:
    """Add a member or change a role; a new lead replaces the old one (cases.assign)."""
    _require(actor, "cases.assign")
    service.add_member(conn, actor, case_id, body)
    return service.detail(conn, actor, case_id)


def remove_member(conn: Connection, actor: Actor, case_id: UUID, user_id: str) -> CaseDetail:
    """Remove a member other than the lead (cases.assign)."""
    _require(actor, "cases.assign")
    service.remove_member(conn, actor, case_id, user_id)
    return service.detail(conn, actor, case_id)


def record_event(conn: Connection, actor: Actor, case_id: UUID, type_: str, data: dict[str, Any]) -> None:
    """Record an event of another module in the case history and the audit log (cases.edit and edit rights on the
    case). type_ must start with one of EXTERNAL_EVENT_PREFIXES; data must be JSON-safe (dates and UUIDs are
    converted). Events are never changed or deleted."""
    _require(actor, "cases.edit")
    if (
        not type_.startswith(EXTERNAL_EVENT_PREFIXES)
        or len(type_) > MAX_EVENT_TYPE
        or type_ in EXTERNAL_EVENT_PREFIXES
    ):
        raise UnprocessableData(
            f"Hodisa turi {', '.join(EXTERNAL_EVENT_PREFIXES)} bilan boshlanishi kerak.",
            code="invalid_event_type",
        )
    service._accessible(conn, case_id, actor, "edit", lock=True)
    service.record_event(conn, case_id, actor, type_, data)


def case_events(conn: Connection, actor: Actor, case_id: UUID) -> list[CaseEventOut]:
    """The case history, oldest first (cases.read)."""
    _require(actor, "cases.read")
    return service.events(conn, actor, case_id)
