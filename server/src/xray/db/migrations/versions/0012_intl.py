"""International benchmark (directive 09 §6.7): schema intl. Operational state only, never prices: product match
definitions (foreign item -> catalogue product and domestic series), their append-only decision history, and the VAT and
PPP reference records with their source evidence. Prices are in the analytical snapshot's `intl` schema
(contracts/intl.py). Every table is append-only (public.xray_reject_mutation).

Drafted on session/intl with down_revision "0009" (the head of platform/v1 on 2026-12-03); the lead re-points
down_revision to the head of the day at merge. Independent of 0010 and 0011.

Revision ID: 0012
Revises: 0009
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0012"
down_revision = "0009"
branch_labels = None
depends_on = None


APPEND_ONLY = ("intl.product_matches", "intl.match_decisions", "intl.vat_rates", "intl.ppp_factors")


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS intl")
    op.create_table(
        "ppp_factors",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("country", sa.Text(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("indicator_id", sa.Text(), nullable=False),
        sa.Column("indicator_label", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("document_name", sa.Text(), nullable=False),
        sa.Column("document_sha256", sa.Text(), nullable=False),
        sa.Column("retrieved_on", sa.Date(), nullable=False),
        sa.Column("note_uz", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("country IN ('UZ', 'KZ', 'KG', 'RU', 'TJ')", name=op.f("ck_ppp_factors_country")),
        sa.CheckConstraint("value > 0", name=op.f("ck_ppp_factors_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ppp_factors")),
        sa.UniqueConstraint(
            "document_sha256", "country", "year", name="uq_ppp_factors_document_country_year"
        ),
        schema="intl",
    )
    op.create_table(
        "vat_rates",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("country", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("rate", sa.Numeric(precision=6, scale=3), nullable=True),
        sa.Column("product_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("legal_reference", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("document_sha256", sa.Text(), nullable=True),
        sa.Column("retrieved_on", sa.Date(), nullable=True),
        sa.Column("note_uz", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "(status = 'verified') = (rate IS NOT NULL)", name=op.f("ck_vat_rates_verified_rate")
        ),
        sa.CheckConstraint("country IN ('UZ', 'KZ', 'KG', 'RU', 'TJ')", name=op.f("ck_vat_rates_country")),
        sa.CheckConstraint("scope IN ('standard', 'reduced_food')", name=op.f("ck_vat_rates_scope")),
        sa.CheckConstraint(
            "status <> 'verified' OR (source_url IS NOT NULL AND quote IS NOT NULL)",
            name=op.f("ck_vat_rates_evidence"),
        ),
        sa.CheckConstraint("status IN ('verified', 'not_verified')", name=op.f("ck_vat_rates_status")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vat_rates")),
        sa.UniqueConstraint("content_sha256", name="uq_vat_rates_content_sha256"),
        schema="intl",
    )
    op.create_table(
        "product_matches",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("country", sa.Text(), nullable=False),
        sa.Column("foreign_item", sa.Text(), nullable=False),
        sa.Column("item_key", sa.Text(), nullable=False),
        sa.Column("foreign_unit", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("domestic_dataset_id", sa.Text(), nullable=False),
        sa.Column("domestic_spec_label", sa.Text(), nullable=False),
        sa.Column("domestic_price_type", sa.Text(), nullable=False),
        sa.Column("comparison_unit", sa.Text(), nullable=False),
        sa.Column("basis_uz", sa.Text(), nullable=False),
        sa.Column("spec_notes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("definition_sha256", sa.Text(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "comparison_unit IN ('kg', 'l', 'pcs')", name=op.f("ck_product_matches_comparison_unit")
        ),
        sa.CheckConstraint("country <> 'UZ'", name=op.f("ck_product_matches_foreign")),
        sa.CheckConstraint(
            "country IN ('UZ', 'KZ', 'KG', 'RU', 'TJ')", name=op.f("ck_product_matches_country")
        ),
        sa.CheckConstraint("origin IN ('curated', 'analyst')", name=op.f("ck_product_matches_origin")),
        sa.ForeignKeyConstraint(
            ["created_by"], ["iam.users.id"], name=op.f("fk_product_matches_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_matches")),
        sa.UniqueConstraint("definition_sha256", name="uq_product_matches_definition_sha256"),
        schema="intl",
    )
    op.create_index(
        "ix_product_matches_product_id", "product_matches", ["product_id"], unique=False, schema="intl"
    )
    op.create_table(
        "match_decisions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.UUID(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("reason_uz", sa.Text(), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("decided_by", sa.UUID(), nullable=True),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "decision IN ('approved', 'needs_review', 'rejected')", name=op.f("ck_match_decisions_decision")
        ),
        sa.CheckConstraint(
            "origin = 'curated' OR decided_by IS NOT NULL", name=op.f("ck_match_decisions_analyst_named")
        ),
        sa.CheckConstraint("origin IN ('curated', 'analyst')", name=op.f("ck_match_decisions_origin")),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["iam.users.id"], name=op.f("fk_match_decisions_decided_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["intl.product_matches.id"],
            name=op.f("fk_match_decisions_match_id_product_matches"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_match_decisions")),
        schema="intl",
    )
    op.create_index(
        "ix_match_decisions_match_id_at", "match_decisions", ["match_id", "at"], unique=False, schema="intl"
    )
    for table in APPEND_ONLY:
        name = table.split(".")[1]
        op.execute(
            f"CREATE TRIGGER intl_{name}_append_only BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION public.xray_reject_mutation()"
        )


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS intl CASCADE")
