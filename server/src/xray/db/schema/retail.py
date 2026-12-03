"""Retail market data (directive 09 §6, decision 40): collection attempts, source products, observations and the
identity links with their review decisions. Prices and availability for analysis live in the analytical snapshot
(`retail.*` and `obs.*` in DuckDB, contracts/retail.py).

Every table is append-only (trigger in migration 0011):
  runs            every collection attempt, failed ones included (a failed attempt is COLLECTION_FAILED evidence)
  source_products a retailer's product as delivered (SKU, GTIN, brand, verbatim description, package); a change of
                  its identifiers is a new row, so a link never silently moves to another product
  observations    the canonical observation of §6.2, one per accepted source row (the parser keeps a product,
                  branch and day once per run)
  identity_links  proposals and analyst links between a source product and a GTIN or a catalogue product
  link_decisions  confirm / reject with the reason; the newest decision is the link's status
Vocabularies come from `xray.contracts.retail`."""

from __future__ import annotations

import typing

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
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

from xray.contracts import retail as c
from xray.db.metadata import metadata
from xray.db.types import MONEY, QTY, enum_check

RUN_STATUSES: tuple[str, ...] = typing.get_args(c.RunStatus)
RUN_ORIGINS: tuple[str, ...] = typing.get_args(c.RunOrigin)
GTIN_STATUSES: tuple[str, ...] = typing.get_args(c.GtinStatus)
SCOPES: tuple[str, ...] = typing.get_args(c.GeographicScope)
PROMOTION: tuple[str, ...] = typing.get_args(c.PromotionStatus)
QUALITY: tuple[str, ...] = typing.get_args(c.QualityStatus)
METHODS: tuple[str, ...] = typing.get_args(c.MatchMethod)
TARGETS: tuple[str, ...] = typing.get_args(c.TargetKind)

runs = Table(
    "runs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", Text, nullable=False),
    Column("dataset_id", Text, nullable=False),
    Column("retailer_id", Text),
    Column("origin", Text, nullable=False),
    Column("file_name", Text),
    Column("file_sha256", Text),
    Column("run_date", Date),
    Column("status", Text, nullable=False),
    Column("listing_complete", Boolean, nullable=False),
    Column("expected_items", Integer),
    Column("collected_items", Integer, nullable=False),
    Column("rejected_rows", Integer, nullable=False),
    Column("schema_fingerprint", Text),
    Column("schema_changed", Boolean, nullable=False),
    Column("failure_reason", Text),
    Column("errors", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("submitted_by", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("status", RUN_STATUSES), name="status"),
    CheckConstraint(enum_check("origin", RUN_ORIGINS), name="origin"),
    CheckConstraint("collected_items >= 0 AND rejected_rows >= 0", name="counts"),
    schema="retail",
)
# One stored delivery per file: a re-delivered file is refused, a failed attempt may be retried.
Index(
    "uq_runs_source_file",
    runs.c.source_id,
    runs.c.file_sha256,
    unique=True,
    postgresql_where=text("status <> 'failed' AND file_sha256 IS NOT NULL"),
)

source_products = Table(
    "source_products",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", Text, nullable=False),
    Column("retailer_id", Text, nullable=False),
    Column("source_sku", Text, nullable=False),
    Column("gtin_raw", Text),
    Column("gtin14", Text),
    Column("gtin_status", Text, nullable=False),
    Column("brand", Text),
    Column("product_name", Text, nullable=False),
    Column("name_script", Text, nullable=False),
    Column("package_quantity", QTY),
    Column("package_unit", Text),
    Column("norm_unit", Text),
    Column("norm_quantity", Numeric(24, 9)),
    Column("package_note", Text),
    Column("identifiers_sha256", Text, nullable=False),
    Column("first_run_id", UUID(as_uuid=True), ForeignKey("retail.runs.id"), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("gtin_status", GTIN_STATUSES), name="gtin_status"),
    UniqueConstraint("source_id", "retailer_id", "source_sku", "identifiers_sha256"),
    schema="retail",
)
Index("ix_source_products_gtin14", source_products.c.gtin14)

observations = Table(
    "observations",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("run_id", UUID(as_uuid=True), ForeignKey("retail.runs.id"), nullable=False),
    Column("source_product_id", UUID(as_uuid=True), ForeignKey("retail.source_products.id"), nullable=False),
    Column("source_row", Integer, nullable=False),
    Column("owner_id", Text),
    Column("branch_key", Text, nullable=False),  # the branch id, or '' for a chain- or region-level price
    Column("geographic_scope", Text, nullable=False),
    Column("region_id", Text),
    Column("regular_price", MONEY),
    Column("promotional_price", MONEY),
    Column("currency", Text, nullable=False),
    Column("promotion_status", Text, nullable=False),
    Column("promotion_start", Date),
    Column("promotion_end", Date),
    Column("availability_status", Text, nullable=False),
    Column("observed_at", DateTime(timezone=True), nullable=False),
    Column("collected_at", DateTime(timezone=True)),
    Column("source_reference", Text),
    Column("quality_status", Text, nullable=False),
    Column("quality_note", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("geographic_scope", SCOPES), name="scope"),
    CheckConstraint(enum_check("promotion_status", PROMOTION), name="promotion"),
    CheckConstraint(enum_check("availability_status", c.STATED_AVAILABILITY), name="availability"),
    CheckConstraint(enum_check("quality_status", QUALITY), name="quality"),
    CheckConstraint("(geographic_scope = 'branch') = (branch_key <> '')", name="branch_scope"),
    CheckConstraint(
        "promotional_price IS NULL OR regular_price IS NULL OR promotional_price <= regular_price",
        name="promo_price",
    ),
    UniqueConstraint("run_id", "source_row"),
    schema="retail",
)

identity_links = Table(
    "identity_links",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_product_id", UUID(as_uuid=True), ForeignKey("retail.source_products.id"), nullable=False),
    Column("relation", Text, nullable=False),
    Column("target_kind", Text, nullable=False),
    Column("target_id", Text, nullable=False),
    Column("product_id", Text),
    Column("norm_unit", Text),
    Column("method", Text, nullable=False),
    Column("score", Numeric(6, 3)),
    Column("evidence", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("initial_status", Text, nullable=False),
    Column("created_by", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(
        enum_check("relation", ("EXACT_PRODUCT_MATCH", "COMPARABLE_UNIT_PRICE")), name="relation"
    ),
    CheckConstraint(enum_check("target_kind", TARGETS), name="target_kind"),
    CheckConstraint(enum_check("method", METHODS), name="method"),
    CheckConstraint(enum_check("initial_status", ("proposed", "confirmed")), name="initial_status"),
    UniqueConstraint("source_product_id", "relation", "target_id"),
    schema="retail",
)

link_decisions = Table(
    "link_decisions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("link_id", UUID(as_uuid=True), ForeignKey("retail.identity_links.id"), nullable=False),
    Column("decision", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("decided_by", Text, nullable=False),
    Column("decided_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("decision", ("confirm", "reject")), name="decision"),
    schema="retail",
)
Index("ix_link_decisions_link_id_decided_at", link_decisions.c.link_id, link_decisions.c.decided_at)
