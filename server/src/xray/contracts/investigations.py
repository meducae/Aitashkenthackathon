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

from xray.core.schemas import ApiModel, Provenance

CaseStatus = Literal[
    "open", "in_review", "awaiting_evidence", "escalated", "closed_no_action", "closed_referred"
]
Priority = Literal["high", "medium", "low"]
EntityId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
MarketId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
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
    priority: Priority | None = (
        None  # None: the assessed tier of the linked signals, or "medium" for a manual case
    )
    signal_ids: list[str] = Field(default_factory=list, max_length=50)
    dataset_id: str | None = None
    product_key: str | None = None
    region_id: str | None = None
    period_start: date | None = None
    period_end: date | None = None
    # The case's data class fixed at creation (e.g. a synthetic evaluation case before any signal or evidence); its
    # family then binds every signal and evidence added later. None: the classes of what is added decide.
    data_class: Provenance | None = None
    # The case's subject when opened from a scope (a seller's DNA, an episode, a district): the entity ids it is about
    # (empty: the market) and the area an aggregate covers (opaque for now, e.g. "district:toshkent_shahri:1726290").
    # Never derived from the signals when not given.
    entity_ids: list[EntityId] = Field(default_factory=list, max_length=50)
    market_id: MarketId | None = None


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
    kind: Literal["observation_set", "analysis_result", "chart", "signal_snapshot"]
    title: Title
    description: Annotated[str, StringConstraints(max_length=4000)] | None = None
    service: str | None = None  # a contract analytics service name (xray.contracts.analytics.SERVICES)
    params: dict[str, Any] = Field(default_factory=dict)
    deal_ids: list[str] = Field(default_factory=list, max_length=500)
    signal_id: str | None = None  # kind=signal_snapshot: the signal frozen as evidence
    dataset_id: str | None = None
    observation_ids: list[str] = Field(default_factory=list, max_length=500)  # the general form of deal_ids
    # kind=analysis_result: the caller's own stored analyst result, frozen as it is (owner-scoped; not re-run).
    # Give either result_id or service + params, never both.
    result_id: str | None = None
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
    # Enough for the web to link to the matrix or episode without a per-signal lookup:
    data_class: str
    dataset_id: str
    engine: str  # the producing run's method_id (surveillance, screening, ...)
    priority_tier: str  # high | medium | low | info
    product_key: str | None
    entity_id: str | None
    price_type: str | None
    period_start: date
    period_end: date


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


class PriorityContributor(ApiModel):
    engine: str  # surveillance | screening | ... (from the run's method_id)
    signal_id: str | None
    signal_key: str | None
    kind: str
    tier: Priority
    data_class: str
    period_start: date | None
    period_end: date | None
    reason: str  # Uzbek: the observed value against its threshold, from the signal


class PriorityAssessment(ApiModel):
    """Transparent case priority (01 module G): the tier, the rule lines that decided it and every contributor. Data
    reliability is a separate dimension and never folded into the tier. Never a probability."""

    tier: Priority | None  # None: nothing to assess
    rule_version: str  # the versioned case_priority rule (ana.monitoring_rules)
    reasons: list[str]
    contributors: list[PriorityContributor]
    reliability: list[str]  # coverage, benchmark size, data class
    note: str  # "Daraja — tekshiruv navbati uchun; ehtimol emas"


class CaseSummary(ApiModel):
    id: str
    number: str
    title: str
    status: CaseStatus
    priority: Priority
    product_key: str | None
    region_id: str | None
    entity_ids: list[str] = Field(
        default_factory=list
    )  # the case's subject entities (CaseCreate); empty: the market
    market_id: str | None = None
    # decision 53: a sample case seeded on the synthetic registry sample (`xray investigations seed-demo`), shown with
    # the "Namuna ma'lumot" badge beside its data class; no request can set it
    demo: bool
    # GET /cases?signal_key=: the requested keys linked to this case (empty without the filter), so one call maps
    # many rows to their cases.
    matched_signal_keys: list[str] = Field(default_factory=list)
    lead: UserRef | None
    signal_count: int
    evidence_count: int
    updated_at: datetime
    created_at: datetime
    priority_assessment: (
        PriorityAssessment  # computed on read from the linked signals; priority stays the analyst's
    )


class CaseDetail(CaseSummary):
    summary: str
    dataset_id: str | None
    period_start: date | None
    period_end: date | None
    outcome_rationale: str | None
    closed_at: datetime | None
    members: list[MemberOut]
    signals: list[CaseSignalOut]
    data_classes: list[
        str
    ]  # the class fixed at creation and every class among the case's signals and evidence
    evidence: list[EvidenceOut]
    notes: list[NoteOut]
    allowed_transitions: list[CaseStatus]  # for the current user
    permissions: list[str]  # what the current user may do on this case: edit, assign, decide, export


class CaseClassCounts(ApiModel):
    """The cases of one data class by status. A case's class is the one kept on it (fixed at creation or taken from its
    first linked signal or evidence); a case with no data yet has data_class None. Never summed across classes."""

    data_class: Provenance | None
    data_class_label: str
    by_status: dict[str, int]  # every CaseStatus, zeros included
    open: int  # open, in_review, awaiting_evidence, escalated
    total: int


class CaseOverview(ApiModel):
    """GET /cases/overview: the command center's case counts (directive 08), over the cases the user may see."""

    scope: Literal["all", "member"]  # all: cases.read_all; member: only the user's own cases
    classes: list[CaseClassCounts]
