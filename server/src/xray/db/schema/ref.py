"""Entity resolution: product mappings with confidence and review, legal entities, branches and verified ownership.

Ownership links are only ever created from an authoritative source or an analyst with documented evidence. Similar
names, prices or addresses never create a link; they can only open a review item in `match_reviews`."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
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

MAPPING_METHODS = ("identifier", "deterministic_rule", "attribute_parse", "fuzzy", "manual")
MAPPING_STATUSES = ("auto_accepted", "needs_review", "confirmed", "rejected")

product_mappings = Table(
    "product_mappings",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("dataset_id", Text, nullable=False),
    Column("raw_key", Text, nullable=False),  # raw spelling, code or identifier as it appears in the source
    Column("product_key", Text),  # canonical comparable product (null when rejected or unresolved)
    Column("method", Text, nullable=False),
    Column("confidence", Numeric(5, 4), nullable=False),
    Column("status", Text, nullable=False),
    Column("evidence", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("reviewed_by", UUID(as_uuid=True)),
    Column("reviewed_at", DateTime(timezone=True)),
    Column("note", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("dataset_id", "raw_key"),
    CheckConstraint(enum_check("method", MAPPING_METHODS), name="method"),
    CheckConstraint(enum_check("status", MAPPING_STATUSES), name="status"),
    schema="ref",
)

legal_entities = Table(
    "legal_entities",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tin", Text),  # company TIN (STIR); individual entrepreneurs are stored only as pseudonyms
    Column("tin_pseudonym", Text),
    Column("name", Text, nullable=False),
    Column("name_keys", JSONB, nullable=False, server_default=text("'{}'::jsonb")),  # strict/base/loose keys
    Column("region_id", Text),
    Column("source_dataset", Text, nullable=False),
    Column("registry_verified", Boolean, nullable=False, server_default=text("false")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("source_dataset", "tin"),
    schema="ref",
)

OWNERSHIP_KINDS = ("branch_of", "parent_subsidiary", "common_owner", "same_beneficial_owner")

ownership_links = Table(
    "ownership_links",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("parent_entity_id", UUID(as_uuid=True), ForeignKey("ref.legal_entities.id"), nullable=False),
    Column("child_entity_id", UUID(as_uuid=True), ForeignKey("ref.legal_entities.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("evidence", Text, nullable=False),  # document reference or authoritative source record
    Column("source", Text, nullable=False),  # authoritative_registry | analyst_documented
    Column("valid_from", Date),
    Column("valid_to", Date),
    Column("created_by", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("retracted_at", DateTime(timezone=True)),
    Column("retracted_by", UUID(as_uuid=True)),
    CheckConstraint(enum_check("kind", OWNERSHIP_KINDS), name="kind"),
    CheckConstraint(enum_check("source", ("authoritative_registry", "analyst_documented")), name="source"),
    CheckConstraint("parent_entity_id <> child_entity_id", name="not_self"),
    schema="ref",
)

match_reviews = Table(
    "match_reviews",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("kind", Text, nullable=False),  # product | merchant
    Column("dataset_id", Text, nullable=False),
    Column("candidate_a", Text, nullable=False),
    Column("candidate_b", Text, nullable=False),
    Column("score", Numeric(5, 4), nullable=False),
    Column("reason", JSONB, nullable=False),  # which keys matched and which differ
    Column("status", Text, nullable=False, server_default=text("'pending'")),
    Column("decided_by", UUID(as_uuid=True)),
    Column("decided_at", DateTime(timezone=True)),
    Column("rationale", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("kind", "dataset_id", "candidate_a", "candidate_b"),
    CheckConstraint(enum_check("status", ("pending", "same", "different")), name="status"),
    Index("ix_match_reviews_status", "status"),
    schema="ref",
)
