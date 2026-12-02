"""Raw layer bookkeeping: the source registry, immutable files (content-addressed), ingestion runs with their
statistics, checkpoints and schema-drift reports, record-level ingestion errors and versioned schema mappings."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

from xray.db.metadata import metadata
from xray.db.types import enum_check

PROVENANCES = (
    "observed_public",
    "observed_authorized",
    "aggregated_observations",
    "estimated_parameters",
    "synthetic_evaluation",
    "simulation_output",
)
SOURCE_KINDS = ("file_bundle", "http_public", "upload_contract", "authorized_api")
INTEGRATION_STATES = ("connected", "manual_upload", "awaiting_authorization", "disabled", "error")
RUN_STATUSES = ("queued", "running", "succeeded", "partially_succeeded", "failed", "cancelled")
RUN_MODES = ("full", "incremental", "backfill", "reprocess")

sources = Table(
    "sources",
    metadata,
    Column("id", Text, primary_key=True),  # slug, e.g. uzex_registry_sample, siat_3780, fiscal_receipts
    Column("name", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("provenance", Text, nullable=False),
    Column("adapter", Text, nullable=False),
    Column("adapter_version", Text, nullable=False),
    Column("config", JSONB, nullable=False, server_default=text("'{}'::jsonb")),  # never secrets
    Column("integration_state", Text, nullable=False),
    Column("integration_note", Text),  # e.g. the exact external prerequisite that is still missing
    Column("description", Text, nullable=False),
    Column("license", Text),
    Column("homepage_url", Text),
    Column("expected_cadence", Text),  # ISO 8601 duration (P1D, P1M) or 'static'
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("provenance", PROVENANCES), name="provenance"),
    CheckConstraint(enum_check("kind", SOURCE_KINDS), name="kind"),
    CheckConstraint(enum_check("integration_state", INTEGRATION_STATES), name="integration_state"),
    schema="src",
)

source_files = Table(
    "source_files",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", Text, ForeignKey("src.sources.id"), nullable=False),
    Column("sha256", Text, nullable=False),
    Column("bytes", BigInteger, nullable=False),
    Column("original_name", Text, nullable=False),
    Column("media_type", Text),
    Column("storage_key", Text, nullable=False),  # object store key (= sha256)
    Column("origin", Text, nullable=False),  # upload | fetch | registered_path
    Column("origin_ref", Text),  # URL fetched or path registered; never contains credentials
    Column("received_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("received_by", UUID(as_uuid=True)),
    Column("detected_encoding", Text),
    Column("row_count", BigInteger),
    Column("columns", ARRAY(Text)),
    # A file may carry its own data class (e.g. a retail upload that is synthetic evaluation data); NULL = source's.
    Column("data_class", Text),
    Column(
        "file_kind", Text, nullable=False, server_default=text("'default'")
    ),  # deals, contracts, monitoring, ...
    Column(
        "status", Text, nullable=False, server_default=text("'received'")
    ),  # received | ingested | rejected
    UniqueConstraint("source_id", "sha256", "original_name"),
    CheckConstraint(f"data_class IS NULL OR {enum_check('data_class', PROVENANCES)}", name="data_class"),
    CheckConstraint(enum_check("origin", ("upload", "fetch", "registered_path")), name="origin"),
    schema="src",
)

schema_mappings = Table(
    "schema_mappings",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", Text, ForeignKey("src.sources.id"), nullable=False),
    Column("file_kind", Text, nullable=False, server_default=text("'default'")),
    Column("version", Integer, nullable=False),
    Column("status", Text, nullable=False),  # draft | active | retired
    # Exact expected headers; `mapping` may also hold patterns (e.g. SIAT adds a month column every month).
    Column("expected_columns", ARRAY(Text), nullable=False),
    Column("mapping", JSONB, nullable=False),  # canonical field -> source column + transform
    Column("notes", Text),
    Column("created_by", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("source_id", "file_kind", "version"),
    CheckConstraint(enum_check("status", ("draft", "active", "retired")), name="status"),
    schema="src",
)

ingestion_runs = Table(
    "ingestion_runs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", Text, ForeignKey("src.sources.id"), nullable=False),
    Column("job_id", UUID(as_uuid=True)),
    Column("status", Text, nullable=False),
    Column("mode", Text, nullable=False),
    Column("schema_mapping_id", UUID(as_uuid=True), ForeignKey("src.schema_mappings.id")),
    Column("file_ids", ARRAY(UUID(as_uuid=True)), nullable=False, server_default=text("'{}'")),
    # read, accepted, accepted_with_limitations, quarantined, rejected, duplicates, skipped, per-rule counts
    Column("stats", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("checkpoint_before", JSONB),
    Column("checkpoint_after", JSONB),
    Column("drift", JSONB),  # schema drift: missing, unexpected and retyped columns versus the mapping
    Column("error", JSONB),
    Column("triggered_by", UUID(as_uuid=True)),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("status", RUN_STATUSES), name="status"),
    CheckConstraint(enum_check("mode", RUN_MODES), name="mode"),
    Index("ix_ingestion_runs_source_id_created_at", "source_id", "created_at"),
    schema="src",
)

ingestion_errors = Table(
    "ingestion_errors",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "run_id", UUID(as_uuid=True), ForeignKey("src.ingestion_runs.id", ondelete="CASCADE"), nullable=False
    ),
    Column("source_file_id", UUID(as_uuid=True), ForeignKey("src.source_files.id")),
    Column("record_ref", Text),  # line number or record key inside the file
    Column("code", Text, nullable=False),
    Column("message", Text, nullable=False),
    Column("excerpt", Text),  # truncated and redacted
    Column("at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_ingestion_errors_run_id", "run_id"),
    schema="src",
)

checkpoints = Table(
    "checkpoints",
    metadata,
    Column("source_id", Text, ForeignKey("src.sources.id"), primary_key=True),
    Column("cursor", JSONB, nullable=False),  # adapter-specific: last date fetched, last record key, ...
    Column("run_id", UUID(as_uuid=True), ForeignKey("src.ingestion_runs.id")),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="src",
)

# Analyst decisions on quarantined or flagged observations of non-fiscal datasets (the exchange registry, retail
# observation files). The snapshot builder applies the latest decision per record; history is never overwritten.
record_decisions = Table(
    "record_decisions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("dataset_id", Text, nullable=False),
    Column("record_id", Text, nullable=False),
    Column("rule_id", Text),
    Column("decision", Text, nullable=False),
    Column("rationale", Text, nullable=False),
    Column("actor_id", UUID(as_uuid=True), nullable=False),
    Column("supersedes_id", UUID(as_uuid=True)),
    Column("at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(
        enum_check("decision", ("accept", "accept_with_limitations", "reject", "keep_quarantined")),
        name="decision",
    ),
    Index("ix_record_decisions_dataset_id_record_id", "dataset_id", "record_id"),
    schema="src",
)
