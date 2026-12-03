"""Analyst result metadata and usage; DNA profile dataset and factor order; append-only notes and one lead per case.

Revision ID: 0005
Revises: 0004
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

PROVENANCE = (
    "observed_public",
    "observed_authorized",
    "aggregated_observations",
    "estimated_parameters",
    "synthetic_evaluation",
    "simulation_output",
)
ERRORS_BEFORE = (
    "provider_unavailable",
    "provider_rate_limited",
    "provider_auth",
    "model_not_found",
    "timeout",
    "budget_exceeded",
    "tool_limit_exceeded",
    "validation_failed",
    "tool_failed",
    "cancelled",
    "internal",
)
ERRORS_AFTER = (*ERRORS_BEFORE[:-1], "refusal", "context_window", "internal")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    op.add_column(
        "analysis_results",
        sa.Column("kind", sa.Text(), server_default=sa.text("''"), nullable=False),
        schema="ai",
    )
    op.add_column(
        "analysis_results",
        sa.Column("title", sa.Text(), server_default=sa.text("''"), nullable=False),
        schema="ai",
    )
    op.add_column("analysis_results", sa.Column("table_name", sa.Text(), nullable=True), schema="ai")
    op.add_column(
        "analysis_results",
        sa.Column("dataset_label", sa.Text(), server_default=sa.text("''"), nullable=False),
        schema="ai",
    )
    op.add_column("analysis_results", sa.Column("provenance", sa.Text(), nullable=True), schema="ai")
    op.add_column(
        "analysis_results",
        sa.Column(
            "eligibility",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        schema="ai",
    )
    op.add_column("analysis_results", sa.Column("tool_call_id", sa.UUID(), nullable=True), schema="ai")
    op.create_foreign_key(
        op.f("fk_analysis_results_tool_call_id_tool_calls"),
        "analysis_results",
        "tool_calls",
        ["tool_call_id"],
        ["id"],
        source_schema="ai",
        referent_schema="ai",
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        op.f("ck_analysis_results_provenance"),
        "analysis_results",
        f"provenance IS NULL OR {_in('provenance', PROVENANCE)}",
        schema="ai",
    )
    op.add_column(
        "analyst_usage_daily",
        sa.Column("cache_write_tokens", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        schema="ai",
    )
    op.drop_constraint(op.f("ck_analysis_runs_error_category"), "analysis_runs", schema="ai", type_="check")
    op.create_check_constraint(
        op.f("ck_analysis_runs_error_category"),
        "analysis_runs",
        f"error_category IS NULL OR {_in('error_category', ERRORS_AFTER)}",
        schema="ai",
    )
    op.add_column("dna_profiles", sa.Column("dataset_id", sa.Text(), nullable=True), schema="ana")
    op.create_index(
        op.f("ix_dna_profiles_dataset_id"), "dna_profiles", ["dataset_id"], unique=False, schema="ana"
    )
    op.add_column("explanation_factors", sa.Column("position", sa.Integer(), nullable=True), schema="ana")
    op.create_index(
        "uq_case_members_one_lead",
        "case_members",
        ["case_id"],
        unique=True,
        schema="inv",
        postgresql_where=sa.text("role = 'lead'"),
    )
    op.execute(
        "CREATE TRIGGER inv_notes_append_only BEFORE UPDATE OR DELETE ON inv.notes "
        "FOR EACH ROW EXECUTE FUNCTION public.xray_reject_mutation()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS inv_notes_append_only ON inv.notes")
    op.drop_index("uq_case_members_one_lead", table_name="case_members", schema="inv")
    op.drop_column("explanation_factors", "position", schema="ana")
    op.drop_index(op.f("ix_dna_profiles_dataset_id"), table_name="dna_profiles", schema="ana")
    op.drop_column("dna_profiles", "dataset_id", schema="ana")
    op.drop_constraint(op.f("ck_analysis_runs_error_category"), "analysis_runs", schema="ai", type_="check")
    op.create_check_constraint(
        op.f("ck_analysis_runs_error_category"),
        "analysis_runs",
        f"error_category IS NULL OR {_in('error_category', ERRORS_BEFORE)}",
        schema="ai",
    )
    op.drop_column("analyst_usage_daily", "cache_write_tokens", schema="ai")
    op.drop_constraint(op.f("ck_analysis_results_provenance"), "analysis_results", schema="ai", type_="check")
    op.drop_constraint(
        op.f("fk_analysis_results_tool_call_id_tool_calls"),
        "analysis_results",
        schema="ai",
        type_="foreignkey",
    )
    for column in (
        "tool_call_id",
        "eligibility",
        "provenance",
        "dataset_label",
        "table_name",
        "title",
        "kind",
    ):
        op.drop_column("analysis_results", column, schema="ai")
