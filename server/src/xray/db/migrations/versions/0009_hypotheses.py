"""Investigation hypotheses (directive 07): schema hyp. Market events, the versioned hypothesis registry, runs,
evaluations, the evidence graph, evidence requests with their review history, analyst records, reviews and
counterfactual comparisons. Rows reference inv.cases by id (ON DELETE RESTRICT); inv.* stays the investigations
module's. Every table is append-only (public.xray_reject_mutation) except hyp.evidence_requests, whose review status
changes with its history in hyp.evidence_request_events.

Revision ID: 0009
Revises: 0008
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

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


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS hyp")
    op.create_table(
        "hypothesis_definitions",
        sa.Column("hypothesis_id", sa.Text(), nullable=False),
        sa.Column("family", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "hypothesis_id ~ '^H[0-9]{2}$'", name=op.f("ck_hypothesis_definitions_hypothesis_id")
        ),
        sa.PrimaryKeyConstraint("hypothesis_id", name=op.f("pk_hypothesis_definitions")),
        schema="hyp",
    )
    op.create_table(
        "hypothesis_versions",
        sa.Column("hypothesis_id", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("methodology_version", sa.Text(), nullable=False),
        sa.Column("method_id", sa.Text(), nullable=False),
        sa.Column("method_version", sa.Text(), nullable=False),
        sa.Column("definition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["hypothesis_id"],
            ["hyp.hypothesis_definitions.hypothesis_id"],
            name=op.f("fk_hypothesis_versions_hypothesis_id_hypothesis_definitions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("hypothesis_id", "version", name=op.f("pk_hypothesis_versions")),
        schema="hyp",
    )
    op.create_table(
        "hypothesis_version_retirements",
        sa.Column("hypothesis_id", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["hypothesis_id", "version"],
            ["hyp.hypothesis_versions.hypothesis_id", "hyp.hypothesis_versions.version"],
            name=op.f("fk_hypothesis_version_retirements_hypothesis_id_hypothesis_versions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("hypothesis_id", "version", name=op.f("pk_hypothesis_version_retirements")),
        schema="hyp",
    )
    op.create_table(
        "market_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("data_class", sa.Text(), nullable=False),
        sa.Column("dataset_id", sa.Text(), nullable=False),
        sa.Column("product_key", sa.Text(), nullable=False),
        sa.Column("price_type", sa.Text(), nullable=False),
        sa.Column("observation_start", sa.Date(), nullable=False),
        sa.Column("observation_end", sa.Date(), nullable=False),
        sa.Column("snapshot_id", sa.Text(), nullable=False),
        sa.Column("observation_count", sa.Integer(), nullable=False),
        sa.Column("observation_set_sha256", sa.Text(), nullable=False),
        sa.Column("event", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "data_class IN ('observed_public', 'observed_authorized', 'aggregated_observations', 'estimated_parameters', 'synthetic_evaluation', 'simulation_output')",
            name=op.f("ck_market_events_data_class"),
        ),
        sa.CheckConstraint(
            "event_type IN ('sudden_price_increase', 'persistent_price_increase', 'structural_change_point', 'repeated_parallel_movement', 'sharp_price_swing', 'abnormal_benchmark_deviation', 'offered_supply_reduction', 'unusual_auction_premium', 'regional_price_divergence', 'wholesale_retail_divergence', 'unusual_price_decrease', 'data_integrity_anomaly', 'analyst_interval', 'simulated_scenario')",
            name=op.f("ck_market_events_event_type"),
        ),
        sa.CheckConstraint(
            "mode IN ('observed', 'synthetic_evaluation', 'simulation')", name=op.f("ck_market_events_mode")
        ),
        sa.CheckConstraint("observation_count > 0", name=op.f("ck_market_events_traceable")),
        sa.CheckConstraint("observation_start <= observation_end", name=op.f("ck_market_events_window")),
        sa.ForeignKeyConstraint(
            ["case_id"], ["inv.cases.id"], name=op.f("fk_market_events_case_id_cases"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["iam.users.id"], name=op.f("fk_market_events_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_market_events")),
        schema="hyp",
    )
    op.create_index(
        "ix_market_events_case_id_created_at",
        "market_events",
        ["case_id", "created_at"],
        unique=False,
        schema="hyp",
    )
    op.create_table(
        "evidence_requests",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("request_key", sa.Text(), nullable=False),
        sa.Column("template_id", sa.Text(), nullable=False),
        sa.Column("review_status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "review_status IN ('proposed', 'requested', 'received', 'under_review', 'accepted', 'rejected', 'not_needed')",
            name=op.f("ck_evidence_requests_review_status"),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["inv.cases.id"],
            name=op.f("fk_evidence_requests_case_id_cases"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["hyp.market_events.id"],
            name=op.f("fk_evidence_requests_event_id_market_events"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evidence_requests")),
        sa.UniqueConstraint("case_id", "request_key", name=op.f("uq_evidence_requests_case_id_request_key")),
        schema="hyp",
    )
    op.create_table(
        "hypothesis_runs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("parent_run_id", sa.UUID(), nullable=True),
        sa.Column("trigger", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("data_class", sa.Text(), nullable=False),
        sa.Column("snapshot_id", sa.Text(), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("retrospective", sa.Boolean(), nullable=False),
        sa.Column("retrospective_reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_files", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("registry_versions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("methodology_version", sa.Text(), nullable=False),
        sa.Column("code_version", sa.Text(), nullable=False),
        sa.Column("method_versions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("analyst_record_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("inherited_from", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "data_class IN ('observed_public', 'observed_authorized', 'aggregated_observations', 'estimated_parameters', 'synthetic_evaluation', 'simulation_output')",
            name=op.f("ck_hypothesis_runs_data_class"),
        ),
        sa.CheckConstraint(
            "mode IN ('observed', 'synthetic_evaluation', 'simulation')", name=op.f("ck_hypothesis_runs_mode")
        ),
        sa.CheckConstraint("status IN ('succeeded', 'partial')", name=op.f("ck_hypothesis_runs_status")),
        sa.CheckConstraint(
            "trigger IN ('initial', 'recalculate', 'evidence_update', 'snapshot_update', 'registry_update')",
            name=op.f("ck_hypothesis_runs_trigger"),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"], ["inv.cases.id"], name=op.f("fk_hypothesis_runs_case_id_cases"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["iam.users.id"], name=op.f("fk_hypothesis_runs_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["hyp.market_events.id"],
            name=op.f("fk_hypothesis_runs_event_id_market_events"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["parent_run_id"],
            ["hyp.hypothesis_runs.id"],
            name=op.f("fk_hypothesis_runs_parent_run_id_hypothesis_runs"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hypothesis_runs")),
        schema="hyp",
    )
    op.create_index(
        "ix_hypothesis_runs_case_id_created_at",
        "hypothesis_runs",
        ["case_id", "created_at"],
        unique=False,
        schema="hyp",
    )
    op.create_index(
        "ix_hypothesis_runs_created_by_created_at",
        "hypothesis_runs",
        ["created_by", "created_at"],
        unique=False,
        schema="hyp",
    )
    op.create_index(
        "ix_hypothesis_runs_event_id_created_at",
        "hypothesis_runs",
        ["event_id", "created_at"],
        unique=False,
        schema="hyp",
    )
    op.create_table(
        "market_event_observations",
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("observation_id", sa.Text(), nullable=False),
        sa.Column("dataset_id", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["hyp.market_events.id"],
            name=op.f("fk_market_event_observations_event_id_market_events"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("event_id", "observation_id", name=op.f("pk_market_event_observations")),
        schema="hyp",
    )
    op.create_table(
        "analyst_records",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("data_class", sa.Text(), nullable=False),
        sa.Column("hypothesis_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("request_id", sa.UUID(), nullable=True),
        sa.Column("attachment_evidence_id", sa.UUID(), nullable=True),
        sa.Column("document_sha256", sa.Text(), nullable=True),
        sa.Column("records", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("verified_by", sa.UUID(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("supersedes", sa.UUID(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "data_class IN ('observed_public', 'observed_authorized', 'aggregated_observations', 'estimated_parameters', 'synthetic_evaluation', 'simulation_output')",
            name=op.f("ck_analyst_records_data_class"),
        ),
        sa.CheckConstraint(
            "NOT verified OR (verified_by IS NOT NULL AND verified_at IS NOT NULL)",
            name=op.f("ck_analyst_records_verifier"),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"], ["inv.cases.id"], name=op.f("fk_analyst_records_case_id_cases"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["iam.users.id"], name=op.f("fk_analyst_records_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["hyp.market_events.id"],
            name=op.f("fk_analyst_records_event_id_market_events"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["hyp.evidence_requests.id"],
            name=op.f("fk_analyst_records_request_id_evidence_requests"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["supersedes"],
            ["hyp.analyst_records.id"],
            name=op.f("fk_analyst_records_supersedes_analyst_records"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by"], ["iam.users.id"], name=op.f("fk_analyst_records_verified_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analyst_records")),
        schema="hyp",
    )
    op.create_index(
        "ix_analyst_records_case_id_created_at",
        "analyst_records",
        ["case_id", "created_at"],
        unique=False,
        schema="hyp",
    )
    op.create_table(
        "evidence_relationships",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Text(), nullable=False),
        sa.Column("relationship", sa.Text(), nullable=False),
        sa.Column("hypothesis_id", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "relationship IN ('SUPPORTS', 'CONTRADICTS', 'CONSISTENT_WITH', 'REQUIRES', 'DEPENDS_ON', 'ALTERNATIVE_TO', 'DERIVED_FROM', 'UNRESOLVED')",
            name=op.f("ck_evidence_relationships_relationship"),
        ),
        sa.CheckConstraint(
            "source_type IN ('market_event', 'hypothesis', 'analytical_test', 'evidence', 'source_observation', 'investigation_action')",
            name=op.f("ck_evidence_relationships_source_type"),
        ),
        sa.CheckConstraint(
            "target_type IN ('market_event', 'hypothesis', 'analytical_test', 'evidence', 'source_observation', 'investigation_action')",
            name=op.f("ck_evidence_relationships_target_type"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["hyp.hypothesis_runs.id"],
            name=op.f("fk_evidence_relationships_run_id_hypothesis_runs"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evidence_relationships")),
        schema="hyp",
    )
    op.create_index(
        "ix_evidence_relationships_run_id", "evidence_relationships", ["run_id"], unique=False, schema="hyp"
    )
    op.create_table(
        "evidence_request_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.UUID(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("from_status", sa.Text(), nullable=True),
        sa.Column("to_status", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("record_id", sa.UUID(), nullable=True),
        sa.Column("run_id", sa.UUID(), nullable=True),
        sa.CheckConstraint(
            "to_status IN ('proposed', 'requested', 'received', 'under_review', 'accepted', 'rejected', 'not_needed')",
            name=op.f("ck_evidence_request_events_to_status"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["iam.users.id"], name=op.f("fk_evidence_request_events_actor_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["hyp.evidence_requests.id"],
            name=op.f("fk_evidence_request_events_request_id_evidence_requests"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evidence_request_events")),
        schema="hyp",
    )
    op.create_index(
        "ix_evidence_request_events_request_id_at",
        "evidence_request_events",
        ["request_id", "at"],
        unique=False,
        schema="hyp",
    )
    op.create_table(
        "evidence_request_snapshots",
        sa.Column("request_id", sa.UUID(), nullable=False),
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("priority_rank", sa.Integer(), nullable=False),
        sa.Column("priority_reason", sa.Text(), nullable=False),
        sa.Column("priority_components", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("current_availability", sa.Text(), nullable=False),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "current_availability IN ('available_in_snapshot', 'public_source_not_ingested', 'requires_authorization', 'analyst_can_provide', 'not_in_platform')",
            name=op.f("ck_evidence_request_snapshots_current_availability"),
        ),
        sa.CheckConstraint("priority_rank >= 1", name=op.f("ck_evidence_request_snapshots_priority_rank")),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["hyp.evidence_requests.id"],
            name=op.f("fk_evidence_request_snapshots_request_id_evidence_requests"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["hyp.hypothesis_runs.id"],
            name=op.f("fk_evidence_request_snapshots_run_id_hypothesis_runs"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("request_id", "run_id", name=op.f("pk_evidence_request_snapshots")),
        schema="hyp",
    )
    op.create_index(
        "ix_evidence_request_snapshots_run_id_priority_rank",
        "evidence_request_snapshots",
        ["run_id", "priority_rank"],
        unique=False,
        schema="hyp",
    )
    op.create_table(
        "hypothesis_evaluations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("hypothesis_id", sa.Text(), nullable=False),
        sa.Column("hypothesis_version", sa.Text(), nullable=False),
        sa.Column("evaluation_status", sa.Text(), nullable=False),
        sa.Column("evidence_assessment", sa.Text(), nullable=True),
        sa.Column("gated", sa.Boolean(), nullable=False),
        sa.Column("method_id", sa.Text(), nullable=False),
        sa.Column("method_version", sa.Text(), nullable=False),
        sa.Column("data_class", sa.Text(), nullable=False),
        sa.Column("retrospective", sa.Boolean(), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result_sha256", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "(evaluation_status = 'EVALUATED') = (evidence_assessment IS NOT NULL)",
            name=op.f("ck_hypothesis_evaluations_two_dimensions"),
        ),
        sa.CheckConstraint(
            "NOT gated OR evaluation_status = 'NOT_EVALUATED'",
            name=op.f("ck_hypothesis_evaluations_gated_not_evaluated"),
        ),
        sa.CheckConstraint(
            "data_class IN ('observed_public', 'observed_authorized', 'aggregated_observations', 'estimated_parameters', 'synthetic_evaluation', 'simulation_output')",
            name=op.f("ck_hypothesis_evaluations_data_class"),
        ),
        sa.CheckConstraint(
            "evaluation_status IN ('NOT_APPLICABLE', 'NOT_EVALUATED', 'INSUFFICIENT_DATA', 'EVALUATED', 'FAILED')",
            name=op.f("ck_hypothesis_evaluations_evaluation_status"),
        ),
        sa.CheckConstraint(
            "evidence_assessment IS NULL OR evidence_assessment IN ('SUPPORTING_EVIDENCE', 'CONSISTENT_WITH_AVAILABLE_DATA', 'MIXED_EVIDENCE', 'CONTRADICTING_EVIDENCE', 'INCONCLUSIVE')",
            name=op.f("ck_hypothesis_evaluations_evidence_assessment"),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["inv.cases.id"],
            name=op.f("fk_hypothesis_evaluations_case_id_cases"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["hypothesis_id", "hypothesis_version"],
            ["hyp.hypothesis_versions.hypothesis_id", "hyp.hypothesis_versions.version"],
            name=op.f("fk_hypothesis_evaluations_hypothesis_id_hypothesis_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["hyp.hypothesis_runs.id"],
            name=op.f("fk_hypothesis_evaluations_run_id_hypothesis_runs"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hypothesis_evaluations")),
        sa.UniqueConstraint(
            "run_id", "hypothesis_id", name=op.f("uq_hypothesis_evaluations_run_id_hypothesis_id")
        ),
        schema="hyp",
    )
    op.create_index(
        "ix_hypothesis_evaluations_case_id_hypothesis_id",
        "hypothesis_evaluations",
        ["case_id", "hypothesis_id"],
        unique=False,
        schema="hyp",
    )
    op.create_table(
        "hypothesis_evidence",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("epistemic_type", sa.Text(), nullable=False),
        sa.Column("data_class", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("dataset_id", sa.Text(), nullable=True),
        sa.Column("snapshot_id", sa.Text(), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("method_id", sa.Text(), nullable=True),
        sa.Column("method_version", sa.Text(), nullable=True),
        sa.Column("shared_key", sa.Text(), nullable=False),
        sa.Column("derived_from", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "data_class IN ('observed_public', 'observed_authorized', 'aggregated_observations', 'estimated_parameters', 'synthetic_evaluation', 'simulation_output')",
            name=op.f("ck_hypothesis_evidence_data_class"),
        ),
        sa.CheckConstraint(
            "epistemic_type IN ('observed', 'model_estimate', 'assumption', 'synthetic_evaluation', 'simulation')",
            name=op.f("ck_hypothesis_evidence_epistemic_type"),
        ),
        sa.CheckConstraint(
            "kind IN ('source_observations', 'analytic_result', 'model_estimate', 'quality_check', 'analyst_record', 'assumption', 'simulation_comparison')",
            name=op.f("ck_hypothesis_evidence_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["inv.cases.id"],
            name=op.f("fk_hypothesis_evidence_case_id_cases"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["hyp.hypothesis_runs.id"],
            name=op.f("fk_hypothesis_evidence_run_id_hypothesis_runs"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hypothesis_evidence")),
        sa.UniqueConstraint("run_id", "shared_key", name=op.f("uq_hypothesis_evidence_run_id_shared_key")),
        schema="hyp",
    )
    op.create_table(
        "analyst_record_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("record_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("by_record_id", sa.UUID(), nullable=True),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("kind IN ('superseded', 'withdrawn')", name=op.f("ck_analyst_record_events_kind")),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["iam.users.id"], name=op.f("fk_analyst_record_events_actor_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["by_record_id"],
            ["hyp.analyst_records.id"],
            name=op.f("fk_analyst_record_events_by_record_id_analyst_records"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["record_id"],
            ["hyp.analyst_records.id"],
            name=op.f("fk_analyst_record_events_record_id_analyst_records"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analyst_record_events")),
        sa.UniqueConstraint("record_id", name=op.f("uq_analyst_record_events_record_id")),
        schema="hyp",
    )
    op.create_table(
        "counterfactual_comparisons",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("evaluation_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("spec_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("run_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["inv.cases.id"],
            name=op.f("fk_counterfactual_comparisons_case_id_cases"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["iam.users.id"], name=op.f("fk_counterfactual_comparisons_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_id"],
            ["hyp.hypothesis_evaluations.id"],
            name=op.f("fk_counterfactual_comparisons_evaluation_id_hypothesis_evaluations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_counterfactual_comparisons")),
        schema="hyp",
    )
    op.create_table(
        "counterfactual_specs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("evaluation_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("mechanism", sa.Text(), nullable=False),
        sa.Column("spec", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("spec_sha256", sa.Text(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["inv.cases.id"],
            name=op.f("fk_counterfactual_specs_case_id_cases"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["iam.users.id"], name=op.f("fk_counterfactual_specs_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_id"],
            ["hyp.hypothesis_evaluations.id"],
            name=op.f("fk_counterfactual_specs_evaluation_id_hypothesis_evaluations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_counterfactual_specs")),
        schema="hyp",
    )
    op.create_index(
        "ix_counterfactual_specs_event_id", "counterfactual_specs", ["event_id"], unique=False, schema="hyp"
    )
    op.create_table(
        "hypothesis_reviews",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("evaluation_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "kind IN ('note', 'accepted_for_case', 'disputed', 'needs_rerun')",
            name=op.f("ck_hypothesis_reviews_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["inv.cases.id"],
            name=op.f("fk_hypothesis_reviews_case_id_cases"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["iam.users.id"], name=op.f("fk_hypothesis_reviews_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_id"],
            ["hyp.hypothesis_evaluations.id"],
            name=op.f("fk_hypothesis_reviews_evaluation_id_hypothesis_evaluations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hypothesis_reviews")),
        schema="hyp",
    )
    op.create_index(
        "ix_hypothesis_reviews_evaluation_id",
        "hypothesis_reviews",
        ["evaluation_id"],
        unique=False,
        schema="hyp",
    )
    for table in APPEND_ONLY:
        name = table.split(".")[1]
        op.execute(
            f"CREATE TRIGGER hyp_{name}_append_only BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION public.xray_reject_mutation()"
        )


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS hyp CASCADE")
