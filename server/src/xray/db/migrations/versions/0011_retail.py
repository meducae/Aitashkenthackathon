"""Retail market data (directive 09 §6, decision 40): schema retail. Operational state only: collection attempts,
source products, observations and the identity links with their decisions (xray/db/schema/retail.py). Prices and
availability for analysis are in the analytical snapshot's `retail` and `obs` schemas (contracts/retail.py). Every
table is append-only (public.xray_reject_mutation).

Drafted on session/fiscal with down_revision "0009" (the head of platform/v1 on 2026-12-03); the lead re-points
down_revision to the head of the day at merge. Independent of 0010 (hypotheses) and 0012 (intl). Generated with
alembic autogenerate from the metadata; the schema and the append-only triggers are added by hand.

Revision ID: 0011
Revises: 0009
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011"
down_revision = "0009"
branch_labels = None
depends_on = None

APPEND_ONLY = ("retail.runs", "retail.source_products", "retail.observations", "retail.identity_links",
               "retail.link_decisions")  # fmt: skip


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS retail")
    op.create_table(
        "runs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("dataset_id", sa.Text(), nullable=False),
        sa.Column("retailer_id", sa.Text(), nullable=True),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=True),
        sa.Column("file_sha256", sa.Text(), nullable=True),
        sa.Column("run_date", sa.Date(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("listing_complete", sa.Boolean(), nullable=False),
        sa.Column("expected_items", sa.Integer(), nullable=True),
        sa.Column("collected_items", sa.Integer(), nullable=False),
        sa.Column("rejected_rows", sa.Integer(), nullable=False),
        sa.Column("schema_fingerprint", sa.Text(), nullable=True),
        sa.Column("schema_changed", sa.Boolean(), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column(
            "errors",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("submitted_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("origin IN ('upload', 'collector', 'demo')", name=op.f("ck_runs_origin")),
        sa.CheckConstraint("status IN ('complete', 'partial', 'failed')", name=op.f("ck_runs_status")),
        sa.CheckConstraint("collected_items >= 0 AND rejected_rows >= 0", name=op.f("ck_runs_counts")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_runs")),
        schema="retail",
    )
    op.create_index(
        "uq_runs_source_file",
        "runs",
        ["source_id", "file_sha256"],
        unique=True,
        schema="retail",
        postgresql_where=sa.text("status <> 'failed' AND file_sha256 IS NOT NULL"),
    )
    op.create_table(
        "source_products",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("retailer_id", sa.Text(), nullable=False),
        sa.Column("source_sku", sa.Text(), nullable=False),
        sa.Column("gtin_raw", sa.Text(), nullable=True),
        sa.Column("gtin14", sa.Text(), nullable=True),
        sa.Column("gtin_status", sa.Text(), nullable=False),
        sa.Column("brand", sa.Text(), nullable=True),
        sa.Column("product_name", sa.Text(), nullable=False),
        sa.Column("name_script", sa.Text(), nullable=False),
        sa.Column("package_quantity", sa.Numeric(precision=18, scale=3), nullable=True),
        sa.Column("package_unit", sa.Text(), nullable=True),
        sa.Column("norm_unit", sa.Text(), nullable=True),
        sa.Column("norm_quantity", sa.Numeric(precision=24, scale=9), nullable=True),
        sa.Column("package_note", sa.Text(), nullable=True),
        sa.Column("identifiers_sha256", sa.Text(), nullable=False),
        sa.Column("first_run_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "gtin_status IN ('valid', 'invalid_check_digit', 'restricted_circulation', 'malformed', 'missing')",
            name=op.f("ck_source_products_gtin_status"),
        ),
        sa.ForeignKeyConstraint(
            ["first_run_id"], ["retail.runs.id"], name=op.f("fk_source_products_first_run_id_runs")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_products")),
        sa.UniqueConstraint(
            "source_id",
            "retailer_id",
            "source_sku",
            "identifiers_sha256",
            name=op.f("uq_source_products_source_id_retailer_id_source_sku_identifiers_sha256"),
        ),
        schema="retail",
    )
    op.create_index("ix_source_products_gtin14", "source_products", ["gtin14"], unique=False, schema="retail")
    op.create_table(
        "identity_links",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("source_product_id", sa.UUID(), nullable=False),
        sa.Column("relation", sa.Text(), nullable=False),
        sa.Column("target_kind", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=True),
        sa.Column("norm_unit", sa.Text(), nullable=True),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("score", sa.Numeric(precision=6, scale=3), nullable=True),
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("initial_status", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "initial_status IN ('proposed', 'confirmed')", name=op.f("ck_identity_links_initial_status")
        ),
        sa.CheckConstraint(
            "method IN ('gtin', 'attribute_rules', 'fuzzy_name', 'analyst', 'demo_seed')",
            name=op.f("ck_identity_links_method"),
        ),
        sa.CheckConstraint(
            "relation IN ('EXACT_PRODUCT_MATCH', 'COMPARABLE_UNIT_PRICE')",
            name=op.f("ck_identity_links_relation"),
        ),
        sa.CheckConstraint(
            "target_kind IN ('gtin', 'catalogue_product', 'source_product')",
            name=op.f("ck_identity_links_target_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["source_product_id"],
            ["retail.source_products.id"],
            name=op.f("fk_identity_links_source_product_id_source_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_identity_links")),
        sa.UniqueConstraint(
            "source_product_id",
            "relation",
            "target_id",
            name=op.f("uq_identity_links_source_product_id_relation_target_id"),
        ),
        schema="retail",
    )
    op.create_table(
        "observations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("source_product_id", sa.UUID(), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Text(), nullable=True),
        sa.Column("branch_key", sa.Text(), nullable=False),
        sa.Column("geographic_scope", sa.Text(), nullable=False),
        sa.Column("region_id", sa.Text(), nullable=True),
        sa.Column("regular_price", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("promotional_price", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("currency", sa.Text(), nullable=False),
        sa.Column("promotion_status", sa.Text(), nullable=False),
        sa.Column("promotion_start", sa.Date(), nullable=True),
        sa.Column("promotion_end", sa.Date(), nullable=True),
        sa.Column("availability_status", sa.Text(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_reference", sa.Text(), nullable=True),
        sa.Column("quality_status", sa.Text(), nullable=False),
        sa.Column("quality_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "(geographic_scope = 'branch') = (branch_key <> '')", name=op.f("ck_observations_branch_scope")
        ),
        sa.CheckConstraint(
            "availability_status IN ('AVAILABLE', 'UNAVAILABLE', 'LIMITED_AVAILABILITY', 'UNKNOWN')",
            name=op.f("ck_observations_availability"),
        ),
        sa.CheckConstraint(
            "geographic_scope IN ('branch', 'chain', 'region')", name=op.f("ck_observations_scope")
        ),
        sa.CheckConstraint(
            "promotion_status IN ('promotion', 'regular', 'unknown')", name=op.f("ck_observations_promotion")
        ),
        sa.CheckConstraint(
            "quality_status IN ('accepted', 'accepted_with_limitations', 'excluded')",
            name=op.f("ck_observations_quality"),
        ),
        sa.CheckConstraint(
            "promotional_price IS NULL OR regular_price IS NULL OR promotional_price <= regular_price",
            name=op.f("ck_observations_promo_price"),
        ),
        sa.ForeignKeyConstraint(["run_id"], ["retail.runs.id"], name=op.f("fk_observations_run_id_runs")),
        sa.ForeignKeyConstraint(
            ["source_product_id"],
            ["retail.source_products.id"],
            name=op.f("fk_observations_source_product_id_source_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_observations")),
        sa.UniqueConstraint("run_id", "source_row", name=op.f("uq_observations_run_id_source_row")),
        schema="retail",
    )
    op.create_table(
        "link_decisions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("link_id", sa.UUID(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("decided_by", sa.Text(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("decision IN ('confirm', 'reject')", name=op.f("ck_link_decisions_decision")),
        sa.ForeignKeyConstraint(
            ["link_id"], ["retail.identity_links.id"], name=op.f("fk_link_decisions_link_id_identity_links")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_link_decisions")),
        schema="retail",
    )
    op.create_index(
        "ix_link_decisions_link_id_decided_at",
        "link_decisions",
        ["link_id", "decided_at"],
        unique=False,
        schema="retail",
    )
    for table in APPEND_ONLY:
        name = table.split(".")[1]
        op.execute(
            f"CREATE TRIGGER retail_{name}_append_only BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION public.xray_reject_mutation()"
        )


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS retail CASCADE")
