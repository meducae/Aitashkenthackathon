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
    Double,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Table,
    Text,
    UniqueConstraint,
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
    # Cartel screening (preserved)
    "group_sync",  # same-direction change by a group of independent sellers, compared with an independent control
    "single_jump",  # one seller's change far outside its own recent distribution
    "change_point",  # structural break in a market or seller series
    "dispersion_drop",  # cross-seller price dispersion collapses (variance screen)
    "concentration",  # concentration rises above a reference level
    "auction_competition",  # weak bidding competition (closing at start price, few distinct buyers)
    "price_similarity",  # persistent residual co-movement of two sellers (statistical, never a relationship)
    # Daily surveillance (directive 04)
    "sudden_price_increase",
    "persistent_price_increase",
    "sharp_price_swing",  # documented condition: 30-day rise >= CBU base rate (Nizom approved by resolution No. 716, point 3)
    "abnormal_market_deviation",
    "repeated_parallel_movement",
    "offered_supply_reduction",
    "unusual_auction_premium",
    "structural_price_change",
    "insufficient_data",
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
    UniqueConstraint("run_id", "signal_key"),  # one signal per key within a run (review M4)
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


monitoring_rules = Table(
    "monitoring_rules",
    metadata,
    # Versioned, configurable thresholds of every surveillance signal. A run records the versions it used.
    Column("rule_id", Text, primary_key=True),  # e.g. persistent_price_increase
    Column("version", Text, primary_key=True),
    Column("params", JSONB, nullable=False),
    Column("legal_basis", Text),  # e.g. "716-son qaror bilan tasdiqlangan Nizomning 3-bandi" when documented
    Column("description_uz", Text, nullable=False),
    Column("active", Boolean, nullable=False, server_default=text("false")),
    Column("created_by", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="ana",
)

price_episodes = Table(
    "price_episodes",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "run_id", UUID(as_uuid=True), ForeignKey("ana.screening_runs.id", ondelete="CASCADE"), nullable=False
    ),
    Column("episode_key", Text, nullable=False),  # stable across runs: series + start date + rule version
    Column("dataset_id", Text, nullable=False),
    Column("data_class", Text, nullable=False),
    Column(
        "series_key", Text, nullable=False
    ),  # entity x product_key x price_type x unit x market/contract type
    Column("entity_id", Text, nullable=False),
    Column("owner_id", Text),
    Column("product_key", Text, nullable=False),
    Column("price_type", Text, nullable=False),
    Column("mode", Text, nullable=False),  # strict | non_decreasing | flat_interrupted
    Column("before_date", Date, nullable=False),  # last observation before the episode
    Column("start_date", Date, nullable=False),
    Column("end_date", Date, nullable=False),
    Column("before_price", Numeric(18, 4), nullable=False),
    Column("end_price", Numeric(18, 4), nullable=False),
    Column("cumulative_pct", Double, nullable=False),  # 100 * (P_end / P_before - 1)
    Column("increases", Integer, nullable=False),
    Column("observed_days", Integer, nullable=False),
    Column("calendar_days", Integer, nullable=False),
    Column("missing_trading_days", Integer, nullable=False),
    Column("status", Text, nullable=False),  # ongoing | closed
    Column("rule_version", Text, nullable=False),
    Column("evidence_refs", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("status", ("ongoing", "closed")), name="status"),
    Index("ix_price_episodes_run_id", "run_id"),
    Index("ix_price_episodes_series_key", "series_key"),
    schema="ana",
)

DNA_STATUSES = ("observed", "estimated", "assumed_for_simulation", "not_identifiable")

dna_profiles = Table(
    "dna_profiles",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    # owner | enterprise | store | branch | market_aggregate | district_aggregate | virtual_agent
    Column("entity_type", Text, nullable=False),
    Column("entity_id", Text, nullable=False),
    Column("owner_id", Text),
    Column("product_key", Text, nullable=False),
    Column("price_type", Text, nullable=False),  # one profile = one price series; types are never mixed
    Column("market_type", Text, nullable=False),  # exchange | wholesale | retail
    Column("geography", JSONB, nullable=False),
    Column("window_start", Date, nullable=False),
    Column("window_end", Date, nullable=False),
    Column("profile_type", Text, nullable=False),  # wholesale | retail | aggregate
    Column(
        "observation_freq", Text, nullable=False
    ),  # day | week | month: never infer daily rigidity from monthly
    Column("input_datasets", JSONB, nullable=False),  # [{dataset_id, data_class, snapshot_id}]
    Column("dataset_id", Text),  # the profiled dataset (migration 0005); NULL for profiles stored before it
    # estimated_parameters when every input is observed-family; a synthetic_evaluation or simulation_output input
    # keeps that class, so a profile of synthetic data never loses its label.
    Column("data_class", Text, nullable=False, server_default=text("'estimated_parameters'")),
    Column("model_version", Text, nullable=False),
    Column("snapshot_id", Text),
    Column("job_id", UUID(as_uuid=True)),
    Column("created_by", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_dna_profiles_entity", "entity_type", "entity_id", "product_key", "price_type"),
    Index("ix_dna_profiles_dataset_id", "dataset_id"),
    schema="ana",
)

dna_parameters = Table(
    "dna_parameters",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "profile_id",
        UUID(as_uuid=True),
        ForeignKey("ana.dna_profiles.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("parameter_id", Text, nullable=False),  # e.g. price_change_frequency, fx_pass_through_l0
    Column(
        "component", Text, nullable=False
    ),  # price_behavior | sensitivity | pass_through | rigidity | competition ...
    Column("value", Double),
    Column("unit", Text),
    Column("method", Text, nullable=False),
    Column("source_dataset", Text, nullable=False),
    Column("period_start", Date),
    Column("period_end", Date),
    Column("n_obs", Integer, nullable=False),
    Column("coverage", Double),
    Column("uncertainty", JSONB),  # {se, ci_low, ci_high, level} where justified
    Column("validation", JSONB),  # out-of-sample metrics, diagnostics
    Column("model_version", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("note_uz", Text),
    CheckConstraint(enum_check("status", DNA_STATUSES), name="status"),
    Index("ix_dna_parameters_profile_id", "profile_id"),
    schema="ana",
)

EVIDENCE_STATES = (
    "supported_by_available_data",
    "consistent_with_available_data",
    "insufficient_evidence",
    "contradicted_by_available_data",
    "not_evaluated",
)

explanation_runs = Table(
    "explanation_runs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("event", JSONB, nullable=False),  # signal id / episode id / explicit series + interval
    Column("product_key", Text, nullable=False),
    Column("scope", JSONB, nullable=False),  # entity, market, geography
    Column("model_spec", JSONB, nullable=False),  # drivers, lags, transformation, training window
    Column("benchmark", JSONB, nullable=False),  # membership rule, members, exclusions, comparability
    Column(
        "results", JSONB, nullable=False
    ),  # observed, expected, residual, interval, decomposition, diagnostics
    Column("status", Text, nullable=False),
    Column("input_datasets", JSONB, nullable=False),
    Column("data_class", Text, nullable=False, server_default=text("'estimated_parameters'")),
    Column("model_version", Text, nullable=False),
    Column("snapshot_id", Text),
    Column("job_id", UUID(as_uuid=True)),
    Column("created_by", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="ana",
)

explanation_factors = Table(
    "explanation_factors",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "run_id",
        UUID(as_uuid=True),
        ForeignKey("ana.explanation_runs.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("factor", Text, nullable=False),  # usd_uzs, wholesale_price, seasonality, common_market_shock, ...
    Column(
        "position", Integer
    ),  # order in the decomposition (migration 0005); NULL for runs stored before it
    Column("factor_class", Text, nullable=False),  # external | internal | competition
    Column("evidence_state", Text, nullable=False),
    Column("contribution_log", Double),  # in log points, only when the decomposition is valid
    Column("contribution_pct", Double),
    Column("interval", JSONB),
    Column("details", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(enum_check("evidence_state", EVIDENCE_STATES), name="evidence_state"),
    CheckConstraint(enum_check("factor_class", ("external", "internal", "competition")), name="factor_class"),
    schema="ana",
)
