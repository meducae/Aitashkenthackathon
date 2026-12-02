"""Investigation workspace API (wave 2). Tables: xray/db/schema/inv.py.

Endpoints (/api/v1):
  GET    /cases?status=&priority=&assignee=&q=&limit=&offset=   Page[CaseSummary]   cases.read (members) | cases.read_all
  POST   /cases                              CaseCreate -> CaseDetail              cases.create (creator becomes lead)
  GET    /cases/{id}                          CaseDetail                            member or cases.read_all
  PATCH  /cases/{id}                          CasePatch -> CaseDetail               cases.edit + member
  POST   /cases/{id}/status                   StatusChange -> CaseDetail            see TRANSITIONS
  POST   /cases/{id}/members                  MemberAdd -> CaseDetail               cases.assign
  DELETE /cases/{id}/members/{user_id}        -> CaseDetail                         cases.assign
  POST   /cases/{id}/notes                    NoteCreate -> NoteOut                 cases.edit + member
  POST   /cases/{id}/signals                  SignalLink -> CaseDetail              cases.edit + member
  POST   /cases/{id}/evidence                 EvidenceCreate -> EvidenceOut         cases.edit + member
  POST   /cases/{id}/attachments              multipart -> EvidenceOut              cases.edit + member
  GET    /cases/{id}/evidence/{evidence_id}   EvidenceDetail (frozen payload)       member or cases.read_all
  GET    /cases/{id}/evidence/{evidence_id}/download  attachment bytes             member or cases.read_all
  GET    /cases/{id}/events                   list[CaseEventOut]
  POST   /cases/{id}/reports                  -> JobRef (202)                       cases.export
  GET    /cases/{id}/reports                  list[ReportOut]
  GET    /reports/{report_id}/download        html or zip                           cases.export + access to the case
  GET    /cases/assignable-users              list[UserRef]                         cases.assign

Evidence is frozen: creating evidence re-runs the named analytics service (or fetches the named observations) on the
current snapshot and stores the full result with its content hash and snapshot id. It never changes afterwards
(database trigger). Every case action is written to inv.case_events and to the audit trail."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from xray.core.schemas import ApiModel

CaseStatus = Literal[
    "open", "in_review", "awaiting_evidence", "escalated", "closed_no_action", "closed_referred"
]
Priority = Literal["high", "medium", "low"]
MemberRole = Literal["lead", "analyst", "reviewer", "observer"]
NoteKind = Literal["note", "alternative_explanation", "decision_rationale", "review_comment"]
FactorStatus = Literal["tested", "supported", "unavailable", "unresolved", "rejected"]

# from-status -> allowed to-statuses; transitions into closed_* or escalated need cases.decide and a rationale.
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "open": ("in_review", "closed_no_action"),
    "in_review": ("awaiting_evidence", "escalated", "closed_no_action", "closed_referred"),
    "awaiting_evidence": ("in_review", "closed_no_action"),
    "escalated": ("in_review", "closed_referred", "closed_no_action"),
    "closed_no_action": ("in_review",),
    "closed_referred": ("in_review",),
}
DECISION_STATUSES = frozenset({"escalated", "closed_no_action", "closed_referred"})

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


class UserRef(ApiModel):
    id: str
    username: str
    display_name: str


class CaseCreate(ApiModel):
    title: Title
    summary: Text
    priority: Priority = "medium"
    signal_ids: list[str] = Field(default_factory=list, max_length=50)
    dataset_id: str | None = None
    product_key: str | None = None
    region_id: str | None = None
    period_start: date | None = None
    period_end: date | None = None


class CasePatch(ApiModel):
    title: Title | None = None
    summary: Text | None = None
    priority: Priority | None = None


class StatusChange(ApiModel):
    to: CaseStatus
    rationale: Text


class MemberAdd(ApiModel):
    user_id: str
    role: MemberRole


class NoteCreate(ApiModel):
    kind: NoteKind = "note"
    supersedes_id: str | None = None  # a correction is a new note that supersedes an earlier one
    body: Text
    factor: Annotated[str, StringConstraints(max_length=80)] | None = None
    factor_status: FactorStatus | None = None


class SignalLink(ApiModel):
    signal_id: str


class EvidenceCreate(ApiModel):
    kind: Literal["observation_set", "analysis_result", "chart"]
    title: Title
    description: Annotated[str, StringConstraints(max_length=4000)] | None = None
    service: str | None = None  # a contract analytics service name (xray.contracts.analytics.SERVICES)
    params: dict[str, Any] = Field(default_factory=dict)
    deal_ids: list[str] = Field(default_factory=list, max_length=500)
    chart: dict[str, Any] | None = None  # chart.v1 descriptor for kind=chart


class MemberOut(ApiModel):
    user: UserRef
    role: MemberRole
    added_at: datetime


class CaseSignalOut(ApiModel):
    signal_key: str
    signal_id: str
    snapshot_id: str
    title: str
    kind: str
    linked_at: datetime


class EvidenceOut(ApiModel):
    id: str
    kind: str
    data_class: str  # directive 04 class of the frozen data
    title: str
    description: str | None
    content_sha256: str
    snapshot_id: str | None
    media_type: str | None
    created_by: UserRef
    created_at: datetime


class EvidenceDetail(EvidenceOut):
    payload: dict[str, Any]


class NoteOut(ApiModel):
    id: str
    kind: NoteKind
    body: str
    factor: str | None
    factor_status: FactorStatus | None
    supersedes_id: str | None
    created_by: UserRef
    created_at: datetime


class CaseEventOut(ApiModel):
    id: int
    at: datetime
    actor: UserRef | None
    type: str
    data: dict[str, Any]


class ReportOut(ApiModel):
    id: str
    format: Literal["html", "zip"]
    data_classes: list[str]
    sha256: str
    bytes: int
    snapshot_id: str | None
    generated_by: UserRef
    generated_at: datetime


class CaseSummary(ApiModel):
    id: str
    number: str
    title: str
    status: CaseStatus
    priority: Priority
    product_key: str | None
    region_id: str | None
    lead: UserRef | None
    signal_count: int
    evidence_count: int
    updated_at: datetime
    created_at: datetime


class CaseDetail(CaseSummary):
    summary: str
    dataset_id: str | None
    period_start: date | None
    period_end: date | None
    outcome_rationale: str | None
    closed_at: datetime | None
    members: list[MemberOut]
    signals: list[CaseSignalOut]
    evidence: list[EvidenceOut]
    notes: list[NoteOut]
    allowed_transitions: list[CaseStatus]  # for the current user
    permissions: list[str]  # what the current user may do on this case: edit, assign, decide, export
