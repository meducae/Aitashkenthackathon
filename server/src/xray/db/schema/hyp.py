"""Investigation hypotheses (directive 07): market events, the versioned registry, runs, evaluations, the evidence
graph, evidence requests, analyst records, reviews and counterfactual comparisons. Linked to cases by id; `inv.*`
stays the investigations module's alone. Cases are never deleted (ON DELETE RESTRICT). Every table is append-only
(trigger in migration 0009) except `evidence_requests`, whose review status changes with its history in
`evidence_request_events`. Vocabularies come from `xray.contracts.hypotheses`."""

from __future__ import annotations

import typing

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from xray.contracts import hypotheses as h
from xray.db.metadata import metadata
from xray.db.schema.src import PROVENANCES as DATA_CLASSES
from xray.db.types import enum_check

EVENT_TYPES: tuple[str, ...] = typing.get_args(h.EventType)
MODES: tuple[str, ...] = typing.get_args(h.EvaluationMode)
STATUSES: tuple[str, ...] = typing.get_args(h.EvaluationStatus)
ASSESSMENTS: tuple[str, ...] = typing.get_args(h.EvidenceAssessment)
RELATIONSHIPS: tuple[str, ...] = typing.get_args(h.RelationshipType)
EVIDENCE_KINDS: tuple[str, ...] = typing.get_args(h.EvidenceKind)
EPISTEMIC_TYPES: tuple[str, ...] = typing.get_args(h.EpistemicType)
NODE_TYPES: tuple[str, ...] = typing.get_args(h.NodeType)
REVIEW_STATUSES: tuple[str, ...] = typing.get_args(h.RequestReviewStatus)
AVAILABILITY: tuple[str, ...] = typing.get_args(h.Availability)
TRIGGERS: tuple[str, ...] = typing.get_args(h.RunTrigger)
RUN_STATUSES = ("succeeded", "partial")
REVIEW_KINDS = ("note", "accepted_for_case", "disputed", "needs_rerun")
RECORD_EVENT_KINDS = ("superseded", "withdrawn")
HYPOTHESIS_ID = "^H[0-9]{2}$"

APPEND_ONLY = (
    "hyp.market_events",
    "hyp.market_event_observations",
    "hyp.hypothesis_definitions",
    "hyp.hypothesis_versions",
    "hyp.hypothesis_version_retirements",
    "hyp.hypothesis_runs",
    "hyp.hypothesis_evaluations",
    "hyp.hypothesis_evidence",
    "hyp.evidence_relationships",
    "hyp.evidence_request_snapshots",
    "hyp.evidence_request_events",
    "hyp.analyst_records",
    "hyp.analyst_record_events",
    "hyp.hypothesis_reviews",
    "hyp.counterfactual_specs",
    "hyp.counterfactual_comparisons",
)


def _case() -> Column:
    return Column(
        "case_id", UUID(as_uuid=True), ForeignKey("inv.cases.id", ondelete="RESTRICT"), nullable=False
    )


def _user(name: str = "created_by", nullable: bool = True) -> Column:
    return Column(name, UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=nullable)


def _at(name: str = "created_at") -> Column:
    return Column(name, DateTime(timezone=True), nullable=False, server_default=func.now())


market_events = Table(
    "market_events",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    _case(),
    Column("event_type", Text, nullable=False),
    Column("origin", Text, nullable=False),
    Column("mode", Text, nullable=False),
    Column("data_class", Text, nullable=False),
    Column("dataset_id", Text, nullable=False),
    Column("product_key", Text, nullable=False),
    Column("price_type", Text, nullable=False),
    Column("observation_start", Date, nullable=False),
    Column("observation_end", Date, nullable=False),
    Column("snapshot_id", Text, nullable=False),
    Column("observation_count", Integer, nullable=False),
    Column("observation_set_sha256", Text, nullable=False),
    # 0010: when the event's last observation became available; the default as-of and the earliest one allowed.
    Column("available_from", Date, nullable=False),
    Column("event", JSONB, nullable=False),  # MarketEvent (observation ids truncated; the full set is below)
    Column("content_sha256", Text, nullable=False),
    _user(),
    _at(),
    CheckConstraint(enum_check("event_type", EVENT_TYPES), name="event_type"),
    CheckConstraint(enum_check("mode", MODES), name="mode"),
    CheckConstraint(enum_check("data_class", DATA_CLASSES), name="data_class"),
    CheckConstraint("observation_start <= observation_end", name="window"),
    CheckConstraint("observation_count > 0", name="traceable"),
    Index("ix_market_events_case_id_created_at", "case_id", "created_at"),
    schema="hyp",
)

market_event_observations = Table(
    "market_event_observations",
    metadata,
    Column(
        "event_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.market_events.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("observation_id", Text, nullable=False),
    Column("dataset_id", Text, nullable=False),
    PrimaryKeyConstraint("event_id", "observation_id"),
    schema="hyp",
)

hypothesis_definitions = Table(
    "hypothesis_definitions",
    metadata,
    Column("hypothesis_id", Text, primary_key=True),
    Column("family", Text, nullable=False),
    _at(),
    CheckConstraint(f"hypothesis_id ~ '{HYPOTHESIS_ID}'", name="hypothesis_id"),
    schema="hyp",
)

hypothesis_versions = Table(
    "hypothesis_versions",
    metadata,
    Column(
        "hypothesis_id",
        Text,
        ForeignKey("hyp.hypothesis_definitions.hypothesis_id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("version", Text, nullable=False),
    Column("methodology_version", Text, nullable=False),
    Column("method_id", Text, nullable=False),
    Column("method_version", Text, nullable=False),
    Column("definition", JSONB, nullable=False),
    Column("content_sha256", Text, nullable=False),
    _at(),
    PrimaryKeyConstraint("hypothesis_id", "version"),
    schema="hyp",
)

hypothesis_version_retirements = Table(
    "hypothesis_version_retirements",
    metadata,
    Column("hypothesis_id", Text, nullable=False),
    Column("version", Text, nullable=False),
    Column("reason", Text, nullable=False),
    _at(),
    PrimaryKeyConstraint("hypothesis_id", "version"),
    ForeignKeyConstraint(
        ["hypothesis_id", "version"],
        ["hyp.hypothesis_versions.hypothesis_id", "hyp.hypothesis_versions.version"],
        ondelete="RESTRICT",
    ),
    schema="hyp",
)

hypothesis_runs = Table(
    "hypothesis_runs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    _case(),
    Column(
        "event_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.market_events.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("parent_run_id", UUID(as_uuid=True), ForeignKey("hyp.hypothesis_runs.id", ondelete="RESTRICT")),
    Column("trigger", Text, nullable=False),
    Column("mode", Text, nullable=False),
    Column("data_class", Text, nullable=False),
    Column("snapshot_id", Text, nullable=False),
    Column("as_of", Date, nullable=False),
    Column("retrospective", Boolean, nullable=False),
    Column("retrospective_reasons", JSONB, nullable=False),
    Column("source_files", JSONB, nullable=False),  # DatasetVersion list: file id, sha256, retrieval date
    Column("registry_versions", JSONB, nullable=False),
    Column("methodology_version", Text, nullable=False),
    Column("code_version", Text, nullable=False),
    Column("method_versions", JSONB, nullable=False),
    Column("analyst_record_ids", JSONB, nullable=False),
    Column("inherited_from", JSONB, nullable=False),
    Column("status", Text, nullable=False),
    Column("job_id", UUID(as_uuid=True)),
    # 0010: the ownership links frozen for the run (known by the end of the as-of day, not retracted by then; review
    # N1) and their sha256; the graph nodes and shared evidence as the engine built them; a recalculation's reason.
    Column("ownership_links", JSONB, nullable=False),
    Column("ownership_links_sha256", Text, nullable=False),
    Column("graph", JSONB, nullable=False),
    Column("reason", Text),
    _user(),
    _at(),
    CheckConstraint(enum_check("trigger", TRIGGERS), name="trigger"),
    CheckConstraint(enum_check("mode", MODES), name="mode"),
    CheckConstraint(enum_check("data_class", DATA_CLASSES), name="data_class"),
    CheckConstraint(enum_check("status", RUN_STATUSES), name="status"),
    Index("ix_hypothesis_runs_event_id_created_at", "event_id", "created_at"),
    Index("ix_hypothesis_runs_case_id_created_at", "case_id", "created_at"),
    Index("ix_hypothesis_runs_created_by_created_at", "created_by", "created_at"),
    schema="hyp",
)

hypothesis_evaluations = Table(
    "hypothesis_evaluations",
    metadata,
    Column("id", Text, primary_key=True),  # the engine's deterministic id (run, hypothesis)
    Column(
        "run_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.hypothesis_runs.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    _case(),
    Column("event_id", UUID(as_uuid=True), nullable=False),
    Column("hypothesis_id", Text, nullable=False),
    Column("hypothesis_version", Text, nullable=False),
    Column("evaluation_status", Text, nullable=False),
    Column("evidence_assessment", Text),
    Column("gated", Boolean, nullable=False),
    Column("method_id", Text, nullable=False),
    Column("method_version", Text, nullable=False),
    Column("data_class", Text, nullable=False),
    Column("retrospective", Boolean, nullable=False),
    Column("result", JSONB, nullable=False),  # HypothesisEvaluation without reviews
    Column("result_sha256", Text, nullable=False),
    _at(),
    CheckConstraint(enum_check("evaluation_status", STATUSES), name="evaluation_status"),
    CheckConstraint(
        f"evidence_assessment IS NULL OR {enum_check('evidence_assessment', ASSESSMENTS)}",
        name="evidence_assessment",
    ),
    CheckConstraint(
        "(evaluation_status = 'EVALUATED') = (evidence_assessment IS NOT NULL)", name="two_dimensions"
    ),
    CheckConstraint("NOT gated OR evaluation_status = 'NOT_EVALUATED'", name="gated_not_evaluated"),
    CheckConstraint(enum_check("data_class", DATA_CLASSES), name="data_class"),
    ForeignKeyConstraint(
        ["hypothesis_id", "hypothesis_version"],
        ["hyp.hypothesis_versions.hypothesis_id", "hyp.hypothesis_versions.version"],
        ondelete="RESTRICT",
    ),
    UniqueConstraint("run_id", "hypothesis_id"),
    Index("ix_hypothesis_evaluations_case_id_hypothesis_id", "case_id", "hypothesis_id"),
    schema="hyp",
)

hypothesis_evidence = Table(
    "hypothesis_evidence",
    metadata,
    Column(
        "id", Text, nullable=False
    ),  # engine id; an analyst record's evidence keeps the record id in every run
    _case(),
    Column(
        "run_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.hypothesis_runs.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    PrimaryKeyConstraint("run_id", "id"),
    Column("kind", Text, nullable=False),
    Column("epistemic_type", Text, nullable=False),
    Column("data_class", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("body", JSONB, nullable=False),  # EvidenceItem
    Column("dataset_id", Text),
    Column("snapshot_id", Text),
    Column("period_start", Date),
    Column("period_end", Date),
    Column("method_id", Text),
    Column("method_version", Text),
    Column("shared_key", Text, nullable=False),
    Column("derived_from", JSONB, nullable=False),
    Column("content_sha256", Text, nullable=False),
    _at(),
    CheckConstraint(enum_check("kind", EVIDENCE_KINDS), name="kind"),
    CheckConstraint(enum_check("epistemic_type", EPISTEMIC_TYPES), name="epistemic_type"),
    CheckConstraint(enum_check("data_class", DATA_CLASSES), name="data_class"),
    UniqueConstraint("run_id", "shared_key"),
    schema="hyp",
)

evidence_relationships = Table(
    "evidence_relationships",
    metadata,
    Column("id", Text, nullable=False),  # engine id, unique within its run
    Column(
        "run_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.hypothesis_runs.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    PrimaryKeyConstraint("run_id", "id"),
    Column("source_type", Text, nullable=False),
    Column("source_id", Text, nullable=False),
    Column("target_type", Text, nullable=False),
    Column("target_id", Text, nullable=False),
    Column("relationship", Text, nullable=False),
    Column("hypothesis_id", Text),
    Column("note", Text),
    _at(),
    CheckConstraint(enum_check("source_type", NODE_TYPES), name="source_type"),
    CheckConstraint(enum_check("target_type", NODE_TYPES), name="target_type"),
    CheckConstraint(enum_check("relationship", RELATIONSHIPS), name="relationship"),
    schema="hyp",
)

evidence_requests = Table(
    "evidence_requests",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    _case(),
    Column(
        "event_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.market_events.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("request_key", Text, nullable=False),
    Column("template_id", Text, nullable=False),
    Column("review_status", Text, nullable=False),
    _at(),
    _at("updated_at"),
    CheckConstraint(enum_check("review_status", REVIEW_STATUSES), name="review_status"),
    UniqueConstraint("case_id", "request_key"),
    schema="hyp",
)

evidence_request_snapshots = Table(
    "evidence_request_snapshots",
    metadata,
    Column(
        "request_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.evidence_requests.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column(
        "run_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.hypothesis_runs.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("priority_rank", Integer, nullable=False),
    Column("priority_reason", Text, nullable=False),
    Column("priority_components", JSONB, nullable=False),
    Column("current_availability", Text, nullable=False),
    Column("body", JSONB, nullable=False),  # the request as derived by that run
    _at(),
    PrimaryKeyConstraint("request_id", "run_id"),
    CheckConstraint("priority_rank >= 1", name="priority_rank"),
    CheckConstraint(enum_check("current_availability", AVAILABILITY), name="current_availability"),
    Index("ix_evidence_request_snapshots_run_id_priority_rank", "run_id", "priority_rank"),
    schema="hyp",
)

evidence_request_events = Table(
    "evidence_request_events",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "request_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.evidence_requests.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    _at("at"),
    _user("actor_id"),
    Column("from_status", Text),
    Column("to_status", Text, nullable=False),
    Column("note", Text),
    Column("record_id", UUID(as_uuid=True)),
    Column("run_id", UUID(as_uuid=True)),
    CheckConstraint(enum_check("to_status", REVIEW_STATUSES), name="to_status"),
    Index("ix_evidence_request_events_request_id_at", "request_id", "at"),
    schema="hyp",
)

analyst_records = Table(
    "analyst_records",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    _case(),
    Column(
        "event_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.market_events.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("title", Text, nullable=False),
    Column("data_class", Text, nullable=False),
    Column("hypothesis_ids", JSONB, nullable=False),
    Column("request_id", UUID(as_uuid=True), ForeignKey("hyp.evidence_requests.id", ondelete="RESTRICT")),
    Column("attachment_evidence_id", UUID(as_uuid=True)),  # inv evidence (read through investigations.api)
    Column("document_sha256", Text),
    Column("records", JSONB, nullable=False),
    Column("verified", Boolean, nullable=False),
    _user("verified_by"),
    Column("verified_at", DateTime(timezone=True)),
    Column("supersedes", UUID(as_uuid=True), ForeignKey("hyp.analyst_records.id", ondelete="RESTRICT")),
    Column("note", Text),
    Column("content_sha256", Text, nullable=False),
    _user(nullable=False),
    _at(),
    CheckConstraint(enum_check("data_class", DATA_CLASSES), name="data_class"),
    CheckConstraint("NOT verified OR (verified_by IS NOT NULL AND verified_at IS NOT NULL)", name="verifier"),
    Index("ix_analyst_records_case_id_created_at", "case_id", "created_at"),
    schema="hyp",
)

analyst_record_events = Table(
    "analyst_record_events",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "record_id",
        UUID(as_uuid=True),
        ForeignKey("hyp.analyst_records.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("kind", Text, nullable=False),
    Column("reason", Text),
    Column("by_record_id", UUID(as_uuid=True), ForeignKey("hyp.analyst_records.id", ondelete="RESTRICT")),
    _user("actor_id", nullable=False),
    _at("at"),
    CheckConstraint(enum_check("kind", RECORD_EVENT_KINDS), name="kind"),
    UniqueConstraint("record_id"),  # a record is superseded or withdrawn once
    schema="hyp",
)

hypothesis_reviews = Table(
    "hypothesis_reviews",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "evaluation_id",
        Text,
        ForeignKey("hyp.hypothesis_evaluations.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    _case(),
    Column("kind", Text, nullable=False),
    Column("note", Text, nullable=False),
    _user(nullable=False),
    _at(),
    CheckConstraint(enum_check("kind", REVIEW_KINDS), name="kind"),
    Index("ix_hypothesis_reviews_evaluation_id", "evaluation_id"),
    schema="hyp",
)

counterfactual_specs = Table(
    "counterfactual_specs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "evaluation_id",
        Text,
        ForeignKey("hyp.hypothesis_evaluations.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    _case(),
    Column("event_id", UUID(as_uuid=True), nullable=False),
    Column("mechanism", Text, nullable=False),
    Column("spec", JSONB, nullable=False),
    Column("spec_sha256", Text, nullable=False),
    _user(),
    _at(),
    Index("ix_counterfactual_specs_event_id", "event_id"),
    schema="hyp",
)

counterfactual_comparisons = Table(
    "counterfactual_comparisons",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "evaluation_id",
        Text,
        ForeignKey("hyp.hypothesis_evaluations.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    _case(),
    Column("spec_ids", JSONB, nullable=False),
    Column("run_ids", JSONB, nullable=False),
    Column("body", JSONB, nullable=False),  # CounterfactualComparison (class simulation_output)
    _user(),
    _at(),
    schema="hyp",
)
