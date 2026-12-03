"""Regulatory product registries (directive 04, regulatory_product_registry).

Registry A (exchange_listed): goods that monopolies and enterprises with >= 50 % state ownership may sell on the
domestic market only through exchange trading, from the annex of Presidential resolution PQ-3386 (14.11.2017),
current consolidated text on lex.uz. Registry B (essential_goods): socially significant goods, Annex 1 of Cabinet of
Ministers resolution No. 716 (19.12.2022). The legal text of every version is stored with URL, retrieval time,
sha256 and edition date; entries are parsed from that text, never hard-coded. An observation is analysed against the
registry version in force on its date."""

from __future__ import annotations

from sqlalchemy import (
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
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

from xray.db.metadata import metadata
from xray.db.types import enum_check

ENTRY_STATUSES = ("verified_from_source", "team_list_unverified", "expired", "superseded")
APPLICABILITY = ("wholesale", "retail", "both")

documents = Table(
    "documents",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("slug", Text, nullable=False, unique=True),  # e.g. pq-3386, vmq-716
    Column("title", Text, nullable=False),
    Column("doc_type", Text, nullable=False),  # presidential_resolution | cabinet_resolution | law | ...
    Column("number", Text, nullable=False),
    Column("adopted_on", Date, nullable=False),
    Column("issuer", Text, nullable=False),
    Column("url", Text, nullable=False),
    Column("language", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    schema="reg",
)

document_versions = Table(
    "document_versions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("document_id", UUID(as_uuid=True), ForeignKey("reg.documents.id"), nullable=False),
    Column("edition_date", Date),  # date of the consolidated edition shown by lex.uz
    Column("retrieved_at", DateTime(timezone=True), nullable=False),
    Column("url", Text, nullable=False),
    Column("sha256", Text, nullable=False),
    Column("storage_key", Text, nullable=False),  # raw page in the object store
    Column("parser_version", Text, nullable=False),
    Column("status", Text, nullable=False),  # current | superseded
    Column("amendments", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("notes", Text),
    UniqueConstraint("document_id", "sha256"),
    CheckConstraint(enum_check("status", ("current", "superseded")), name="status"),
    schema="reg",
)

registries = Table(
    "registries",
    metadata,
    Column("id", Text, primary_key=True),  # exchange_listed | essential_goods
    Column("name_uz", Text, nullable=False),
    Column("description_uz", Text, nullable=False),
    Column("document_id", UUID(as_uuid=True), ForeignKey("reg.documents.id")),
    schema="reg",
)

entries = Table(
    "entries",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("registry_id", Text, ForeignKey("reg.registries.id"), nullable=False),
    Column("document_version_id", UUID(as_uuid=True), ForeignKey("reg.document_versions.id")),
    Column("position", Text, nullable=False),  # as numbered in the legal text
    Column("official_name", Text, nullable=False),  # verbatim from the text
    Column("name_uz", Text),
    Column("name_uzc", Text),
    Column("name_ru", Text),
    Column("classification_code", Text),  # HS / TN VED / MXIK when the source gives one
    Column("applicability", Text, nullable=False),
    Column("units", ARRAY(Text), nullable=False, server_default=text("'{}'")),
    Column(
        "footnotes", JSONB, nullable=False, server_default=text("'[]'::jsonb")
    ),  # e.g. exchange-only marks
    Column("status", Text, nullable=False),
    Column("effective_from", Date),
    Column("effective_to", Date),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("registry_id", "document_version_id", "position"),
    CheckConstraint(enum_check("status", ENTRY_STATUSES), name="status"),
    CheckConstraint(enum_check("applicability", APPLICABILITY), name="applicability"),
    schema="reg",
)

entry_products = Table(
    "entry_products",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("entry_id", UUID(as_uuid=True), ForeignKey("reg.entries.id"), nullable=False),
    Column(
        "product_id", Text, nullable=False
    ),  # canonical analytical product (norm.products / obs.product_id)
    Column("mapping_rule", JSONB, nullable=False),  # how source names/codes map to this entry
    Column("method", Text, nullable=False),  # identifier | deterministic_rule | manual
    Column("confidence", Numeric(5, 4), nullable=False),
    Column("status", Text, nullable=False),  # auto_accepted | needs_review | confirmed | rejected
    Column("reviewed_by", UUID(as_uuid=True)),
    Column("reviewed_at", DateTime(timezone=True)),
    UniqueConstraint("entry_id", "product_id"),
    schema="reg",
)

monitoring_requirements = Table(
    "monitoring_requirements",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("document_version_id", UUID(as_uuid=True), ForeignKey("reg.document_versions.id"), nullable=False),
    Column("code", Text, nullable=False),  # e.g. sharp_price_swing_30d
    # Where in the text, e.g. "716-son qaror bilan tasdiqlangan Nizomning 3-bandi".
    Column("clause", Text, nullable=False),
    Column("description_uz", Text, nullable=False),
    Column("parameters", JSONB, nullable=False),  # e.g. {"window_days": 30, "threshold": "cbu_base_rate"}
    Column("status", Text, nullable=False),  # verified_from_source | interpretation_needs_review
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("document_version_id", "code"),
    Index("ix_monitoring_requirements_code", "code"),
    schema="reg",
)

reference_rates = Table(
    "reference_rates",
    metadata,
    # Official reference values that monitoring rules compare against (e.g. the CBU base rate for sharp price swings).
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("rate_id", Text, nullable=False),  # cbu_base_rate
    Column("value", Numeric(9, 4), nullable=False),  # percent per year
    Column("effective_from", Date, nullable=False),
    Column("effective_to", Date),
    Column("source_url", Text, nullable=False),
    Column("retrieved_at", DateTime(timezone=True), nullable=False),
    Column("sha256", Text),
    UniqueConstraint("rate_id", "effective_from"),
    schema="reg",
)
