"""Investigation layer: cases, members, linked signals, immutable evidence, notes and alternative explanations,
the case event history and generated reports. Evidence rows are frozen copies with a content hash; a trigger in the
migration rejects UPDATE and DELETE on evidence and events."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from xray.db.metadata import metadata
from xray.db.schema.src import PROVENANCES as DATA_CLASSES
from xray.db.types import enum_check

CASE_STATUSES = ("open", "in_review", "awaiting_evidence", "escalated", "closed_no_action", "closed_referred")
CASE_PRIORITIES = ("high", "medium", "low")
MEMBER_ROLES = ("lead", "analyst", "reviewer", "observer")
EVIDENCE_KINDS = (
    "signal_snapshot",
    "observation_set",
    "chart",
    "analysis_result",
    "attachment",
    "external_document",
)
NOTE_KINDS = ("note", "alternative_explanation", "decision_rationale", "review_comment")
FACTOR_STATUSES = ("tested", "supported", "unavailable", "unresolved", "rejected")

cases = Table(
    "cases",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("number", Text, nullable=False, unique=True),  # TK-2026-0001
    Column("title", Text, nullable=False),
    Column("summary", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("priority", Text, nullable=False),
    Column("dataset_id", Text),
    Column("product_key", Text),
    Column("region_id", Text),
    Column("period_start", Date),
    Column("period_end", Date),
    Column("outcome_rationale", Text),
    Column("created_by", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("closed_at", DateTime(timezone=True)),
    Column("data_class", Text),  # fixed at creation (CaseCreate.data_class); NULL: the added items decide
    Column(
        "entity_ids", JSONB, nullable=False, server_default=text("'[]'::jsonb")
    ),  # the subject; []: the market
    Column("market_id", Text),  # the area an aggregate covers (CaseCreate.market_id)
    # decision 53: a sample case, set only by `xray investigations seed-demo` (never by CaseCreate)
    Column("demo", Boolean, nullable=False, server_default=text("false")),
    CheckConstraint(enum_check("status", CASE_STATUSES), name="status"),
    CheckConstraint(enum_check("priority", CASE_PRIORITIES), name="priority"),
    CheckConstraint(enum_check("data_class", DATA_CLASSES), name="data_class"),
    CheckConstraint("jsonb_typeof(entity_ids) = 'array'", name="entity_ids_array"),
    Index("ix_cases_status_updated_at", "status", "updated_at"),
    schema="inv",
)

case_members = Table(
    "case_members",
    metadata,
    Column("case_id", UUID(as_uuid=True), ForeignKey("inv.cases.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", UUID(as_uuid=True), ForeignKey("iam.users.id"), primary_key=True),
    Column("role", Text, nullable=False),
    Column("added_by", UUID(as_uuid=True), nullable=False),
    Column("added_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("role", MEMBER_ROLES), name="role"),
    # At most one lead per case (migration 0005); the service also locks the case row.
    Index("uq_case_members_one_lead", "case_id", unique=True, postgresql_where=text("role = 'lead'")),
    schema="inv",
)

case_signals = Table(
    "case_signals",
    metadata,
    Column("case_id", UUID(as_uuid=True), ForeignKey("inv.cases.id", ondelete="CASCADE"), primary_key=True),
    Column("signal_key", Text, primary_key=True),
    Column("signal_id", UUID(as_uuid=True), nullable=False),  # the signal version that was linked
    Column("snapshot_id", Text, nullable=False),
    Column("linked_by", UUID(as_uuid=True), nullable=False),
    Column("linked_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="inv",
)

evidence_items = Table(
    "evidence_items",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("case_id", UUID(as_uuid=True), ForeignKey("inv.cases.id", ondelete="CASCADE"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("description", Text),
    Column("payload", JSONB, nullable=False),  # frozen data: values, query, method version, source rows
    Column("content_sha256", Text, nullable=False),
    Column("storage_key", Text),  # attachments and rendered exports in the object store
    Column("media_type", Text),
    Column("snapshot_id", Text),
    Column("data_class", Text, nullable=False),  # directive 04 class of the frozen data; reports badge it
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("kind", EVIDENCE_KINDS), name="kind"),
    CheckConstraint(enum_check("data_class", DATA_CLASSES), name="data_class"),
    Index("ix_evidence_items_case_id", "case_id"),
    schema="inv",
)

notes = Table(
    "notes",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("case_id", UUID(as_uuid=True), ForeignKey("inv.cases.id", ondelete="CASCADE"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("body", Text, nullable=False),
    Column("factor", Text),  # for alternative explanations: exchange_rate, seasonality, input_costs, ...
    Column("factor_status", Text),
    Column("supersedes_id", UUID(as_uuid=True)),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("kind", NOTE_KINDS), name="kind"),
    CheckConstraint(
        f"factor_status IS NULL OR {enum_check('factor_status', FACTOR_STATUSES)}", name="factor_status"
    ),
    Index("ix_notes_case_id", "case_id"),
    schema="inv",
)

case_events = Table(
    "case_events",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("case_id", UUID(as_uuid=True), ForeignKey("inv.cases.id", ondelete="CASCADE"), nullable=False),
    Column("at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("actor_id", UUID(as_uuid=True)),
    Column("type", Text, nullable=False),
    Column("data", JSONB, nullable=False),
    Index("ix_case_events_case_id_at", "case_id", "at"),
    schema="inv",
)

reports = Table(
    "reports",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("case_id", UUID(as_uuid=True), ForeignKey("inv.cases.id", ondelete="CASCADE"), nullable=False),
    Column("format", Text, nullable=False),  # html | zip
    Column("storage_key", Text, nullable=False),
    Column("sha256", Text, nullable=False),
    Column("bytes", BigInteger, nullable=False),
    Column("snapshot_id", Text),
    Column("data_classes", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("job_id", UUID(as_uuid=True)),
    Column("generated_by", UUID(as_uuid=True), nullable=False),
    Column("generated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("format", ("html", "zip")), name="format"),
    schema="inv",
)
