"""Analytical registry. DuckDB snapshot files hold the analytical data (xray.warehouse.contract); this schema records
which snapshot exists, what went into it, which screening runs used it, the signals they produced, the analysts'
triage of each signal (kept across runs by `signal_key`) and the model registry."""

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
    Integer,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from xray.db.metadata import metadata
from xray.db.types import enum_check

snapshots = Table(
    "snapshots",
    metadata,
    Column("id", Text, primary_key=True),  # snp_<utc stamp>_<rand>
    Column("status", Text, nullable=False),  # building | ready | failed | retired
    Column("job_id", UUID(as_uuid=True)),
    Column("code_version", Text, nullable=False),
    # Exact inputs: source file ids + sha256, the record-decision and fiscal-review watermarks, reference versions.
    Column("inputs", JSONB, nullable=False),
    Column("params", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("stats", JSONB, nullable=False, server_default=text("'{}'::jsonb")),  # row counts, timings, checks
    Column("path", Text),
    Column("bytes", BigInteger),
    Column("is_current", Boolean, nullable=False, server_default=text("false")),
    Column("error", JSONB),
    Column("created_by", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("finished_at", DateTime(timezone=True)),
    CheckConstraint(enum_check("status", ("building", "ready", "failed", "retired")), name="status"),
    Index("uq_snapshots_current", "is_current", unique=True, postgresql_where=text("is_current")),
    schema="ana",
)

screening_runs = Table(
    "screening_runs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("snapshot_id", Text, ForeignKey("ana.snapshots.id"), nullable=False),
    Column("method_id", Text, nullable=False),  # e.g. exchange_weekly_sync, retail_daily_sync, single_jump
    Column("method_version", Text, nullable=False),
    Column("dataset_id", Text, nullable=False),
    Column("params", JSONB, nullable=False),
    Column("status", Text, nullable=False),
    Column("job_id", UUID(as_uuid=True)),
    Column("stats", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("error", JSONB),
    Column("triggered_by", UUID(as_uuid=True)),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(
        enum_check("status", ("queued", "running", "succeeded", "failed", "cancelled")), name="status"
    ),
    Index("ix_screening_runs_snapshot_id", "snapshot_id"),
    schema="ana",
)

SIGNAL_KINDS = (
    "group_sync",  # same-direction change by a group of independent sellers, compared with an independent control
    "single_jump",  # one seller's change far outside its own recent distribution
    "change_point",  # structural break in a market or seller series
    "dispersion_drop",  # cross-seller price dispersion collapses (variance screen)
    "concentration",  # concentration rises above a reference level
    "auction_competition",  # weak bidding competition (closing at start price, few distinct buyers)
    "price_similarity",  # persistent residual co-movement of two sellers (statistical, never a relationship)
)
PRIORITY_TIERS = ("high", "medium", "low", "info")

signals = Table(
    "signals",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "run_id", UUID(as_uuid=True), ForeignKey("ana.screening_runs.id", ondelete="CASCADE"), nullable=False
    ),
    Column(
        "signal_key", Text, nullable=False
    ),  # stable fingerprint across runs: kind + product + entities + period
    Column("kind", Text, nullable=False),
    Column("dataset_id", Text, nullable=False),
    Column("provenance", Text, nullable=False),
    Column("product_key", Text),
    Column("region_id", Text),
    Column("direction", Text),  # up | down
    Column("period_start", Date, nullable=False),
    Column("period_end", Date, nullable=False),
    Column("selected_date", Date),
    Column("title", Text, nullable=False),  # deterministic, generated from the metrics
    Column("metrics", JSONB, nullable=False),
    Column("entities", JSONB, nullable=False),  # group members, control members, with per-entity values
    Column("priority_rank", Integer),
    Column("priority_tier", Text, nullable=False),
    Column("priority_components", JSONB, nullable=False),  # each contributor with value, threshold and weight
    Column("reliability", JSONB, nullable=False),  # coverage, benchmark quality, data-integrity state
    Column(
        "alternatives", JSONB, nullable=False
    ),  # alternative explanations with tested|supported|unavailable|unresolved
    Column("evidence_refs", JSONB, nullable=False),  # observation ids in the snapshot, with their roles
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("kind", SIGNAL_KINDS), name="kind"),
    CheckConstraint(enum_check("priority_tier", PRIORITY_TIERS), name="priority_tier"),
    Index("ix_signals_run_id_priority_rank", "run_id", "priority_rank"),
    Index("ix_signals_signal_key", "signal_key"),
    Index("ix_signals_product_key", "product_key"),
    schema="ana",
)

signal_states = Table(
    "signal_states",
    metadata,
    Column("signal_key", Text, primary_key=True),
    Column("status", Text, nullable=False),  # new | reviewing | dismissed | escalated
    Column("reason", Text),
    Column("case_id", UUID(as_uuid=True)),
    Column("updated_by", UUID(as_uuid=True)),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("status", ("new", "reviewing", "dismissed", "escalated")), name="status"),
    schema="ana",
)

models = Table(
    "models",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("kind", Text, nullable=False),  # isolation_forest_rerank | seller_clustering | ...
    Column("version", Text, nullable=False),
    Column("status", Text, nullable=False),  # experimental | enabled | rejected | retired
    Column("dataset_id", Text, nullable=False),
    Column("snapshot_id", Text, ForeignKey("ana.snapshots.id")),
    Column("features", JSONB, nullable=False),
    Column("params", JSONB, nullable=False),
    Column("training_window", JSONB, nullable=False),  # train / validation / test periods (temporal split)
    Column("metrics", JSONB, nullable=False),  # held-out metrics, with the baseline for comparison
    Column(
        "decision", Text, nullable=False
    ),  # why it is enabled or rejected, from measured incremental value
    Column("artifact_key", Text),
    Column("created_by", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("status", ("experimental", "enabled", "rejected", "retired")), name="status"),
    schema="ana",
)
