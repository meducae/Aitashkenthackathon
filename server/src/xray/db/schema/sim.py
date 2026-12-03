"""Market simulation laboratory (directive 04, market_digital_twin and its calibration/evaluation sections).

Configuration, run metadata, truth and results live here; the bulk daily observations of a run are an immutable
DuckDB/Parquet artefact in the object store (artifact_key + sha256), with data class simulation_output.
`truth_events` is readable only through the evaluation service (module boundary, enforced by a test): detector
features never see it."""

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
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from xray.db.metadata import metadata
from xray.db.types import enum_check

RUN_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")
IDENTIFIABILITY = (
    "directly_observed",
    "estimated_from_data",
    "borrowed_from_research",
    "scenario_assumption",
    "unidentified",
)

parameter_sets = Table(
    "parameter_sets",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("name", Text, nullable=False),
    Column("version", Integer, nullable=False),
    Column("status", Text, nullable=False),  # draft | active | retired
    # [{name, scope, value | distribution, unit, source, method, valid_range, calibration_date,
    #   identifiability (IDENTIFIABILITY), sensitivity, uncertainty, dna_parameter_refs}]
    Column("parameters", JSONB, nullable=False),
    Column("calibration_run_id", UUID(as_uuid=True)),
    Column("created_by", UUID(as_uuid=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("status", ("draft", "active", "retired")), name="status"),
    schema="sim",
)

scenarios = Table(
    "scenarios",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("name", Text, nullable=False),
    Column("spec_version", Text, nullable=False),  # scenario.v1 (xray.contracts.simulation)
    Column("spec", JSONB, nullable=False),
    Column("validation", JSONB),  # result of POST /simulation/scenarios/{id}/validate
    Column("validated_at", DateTime(timezone=True)),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="sim",
)

runs = Table(
    "runs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("scenario_id", UUID(as_uuid=True), ForeignKey("sim.scenarios.id"), nullable=False),
    Column("role", Text, nullable=False),  # baseline | scenario
    Column("paired_run_id", UUID(as_uuid=True)),  # the matched baseline (common random numbers)
    Column("parameter_set_id", UUID(as_uuid=True), ForeignKey("sim.parameter_sets.id")),
    Column("seed", Text, nullable=False),  # SeedSequence entropy, as text
    Column("replicate", Integer, nullable=False, server_default=text("0")),
    Column("horizon_days", Integer, nullable=False),
    Column("n_agents", Integer, nullable=False),
    Column("n_products", Integer, nullable=False),
    Column("status", Text, nullable=False),
    Column("job_id", UUID(as_uuid=True)),
    Column("engine_version", Text, nullable=False),
    Column("artifact_key", Text),  # object store: observations (DuckDB or Parquet)
    Column("artifact_sha256", Text),
    Column("artifact_rows", BigInteger),
    Column("summary", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("metrics", JSONB, nullable=False, server_default=text("'{}'::jsonb")),  # timings, memory, checks
    Column("progress", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("error", JSONB),
    Column("data_class", Text, nullable=False, server_default=text("'simulation_output'")),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
    CheckConstraint(enum_check("status", RUN_STATUSES), name="status"),
    CheckConstraint(enum_check("role", ("baseline", "scenario")), name="role"),
    CheckConstraint("data_class = 'simulation_output'", name="data_class"),
    Index("ix_runs_scenario_id", "scenario_id"),
    schema="sim",
)

truth_events = Table(
    "truth_events",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("run_id", UUID(as_uuid=True), ForeignKey("sim.runs.id", ondelete="CASCADE"), nullable=False),
    # common_cost_shock | independent_increase | seasonal_demand | chain_central_pricing | promotion_end |
    # missing_observations | product_mismatch | price_leadership | coordinated_parallel | supply_disruption |
    # contaminated_records
    Column("mechanism", Text, nullable=False),
    Column("agents", JSONB, nullable=False),
    Column("owners", JSONB, nullable=False),
    Column("product_key", Text, nullable=False),
    Column("geo_scope", JSONB, nullable=False),
    Column("start_day", Integer, nullable=False),
    Column("end_day", Integer, nullable=False),
    Column("expected_classification", Text, nullable=False),  # what a correct analysis should conclude
    Index("ix_truth_events_run_id", "run_id"),
    schema="sim",
)

detector_evaluations = Table(
    "detector_evaluations",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("run_ids", JSONB, nullable=False),
    Column("detector", Text, nullable=False),  # method id
    Column("detector_version", Text, nullable=False),
    Column("params", JSONB, nullable=False),
    Column("split", Text, nullable=False),  # development | test (independent seeds)
    Column(
        "metrics", JSONB, nullable=False
    ),  # precision@5, recall@20, event-level P/R, delay, false signals...
    Column("status", Text, nullable=False),
    Column("job_id", UUID(as_uuid=True)),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("split", ("development", "test")), name="split"),
    schema="sim",
)

consumer_impacts = Table(
    "consumer_impacts",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("baseline_run_id", UUID(as_uuid=True), ForeignKey("sim.runs.id"), nullable=False),
    Column("scenario_run_id", UUID(as_uuid=True), ForeignKey("sim.runs.id"), nullable=False),
    Column("product_key", Text),
    Column("geo_scope", JSONB, nullable=False),
    Column("period", JSONB, nullable=False),
    Column("method", Text, nullable=False),  # fixed_basket | simulated_expenditure | consumer_surplus
    Column(
        "reference_quantities", JSONB, nullable=False
    ),  # Q_reference with its source (assumed / simulated)
    Column("values", JSONB, nullable=False),
    Column("uncertainty", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="sim",
)

calibration_runs = Table(
    "calibration_runs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("method", Text, nullable=False),  # simulated_moments | abc | robust_regression | ...
    Column("targets", JSONB, nullable=False),  # observed moments with dataset ids and data classes
    Column("input_parameter_set_id", UUID(as_uuid=True), ForeignKey("sim.parameter_sets.id")),
    Column("output_parameter_set_id", UUID(as_uuid=True), ForeignKey("sim.parameter_sets.id")),
    Column("windows", JSONB, nullable=False),  # calibration vs validation windows (independent)
    Column("results", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("status", Text, nullable=False),
    Column("job_id", UUID(as_uuid=True)),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="sim",
)
