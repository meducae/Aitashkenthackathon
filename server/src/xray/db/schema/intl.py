"""International benchmark (directive 09 §6.7): operational state only, never prices. Product match definitions
(foreign item -> catalogue product and domestic series), their append-only decision history (the newest decision is
the match's status), and the VAT and PPP reference records with their source evidence. Prices live in the analytical
snapshot (`intl.*` in DuckDB, contracts/intl.py). Every table is append-only (trigger in migration 0012): a changed
definition or reference is a new row with a new content hash, never an edit. Vocabularies come from
`xray.contracts.intl`."""

from __future__ import annotations

import typing

from sqlalchemy import (
    BigInteger,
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
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from xray.contracts import intl as c
from xray.db.metadata import metadata
from xray.db.types import enum_check

COUNTRIES: tuple[str, ...] = typing.get_args(c.Country)
UNITS: tuple[str, ...] = typing.get_args(c.ComparisonUnit)
STATUSES: tuple[str, ...] = typing.get_args(c.MatchStatus)
ORIGINS: tuple[str, ...] = typing.get_args(c.MatchOrigin)
VAT_SCOPES: tuple[str, ...] = typing.get_args(c.VatScope)
REFERENCE_STATUSES: tuple[str, ...] = typing.get_args(c.ReferenceStatus)

APPEND_ONLY = (
    "intl.product_matches",
    "intl.match_decisions",
    "intl.vat_rates",
    "intl.ppp_factors",
)


def _at(name: str = "created_at") -> Column:
    return Column(name, DateTime(timezone=True), nullable=False, server_default=func.now())


# A match definition: one foreign item of one source paired with one domestic series of one catalogue product. The
# definition's fields are hashed (definition_sha256); a changed definition is a new row.
product_matches = Table(
    "product_matches",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", Text, nullable=False),
    Column("country", Text, nullable=False),
    Column("foreign_item", Text, nullable=False),  # the item as published, verbatim
    Column("item_key", Text, nullable=False),  # whitespace collapsed, lower-cased: the match key
    Column("foreign_unit", Text, nullable=False),  # the unit as published
    Column("product_id", Text, nullable=False),
    Column("domestic_dataset_id", Text, nullable=False),
    Column("domestic_spec_label", Text, nullable=False),
    Column("domestic_price_type", Text, nullable=False),
    Column("comparison_unit", Text, nullable=False),
    Column("basis_uz", Text, nullable=False),
    Column("spec_notes", JSONB, nullable=False),
    Column("origin", Text, nullable=False),
    Column("definition_sha256", Text, nullable=False),
    Column("created_by", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=True),
    _at(),
    CheckConstraint(enum_check("country", COUNTRIES), name="country"),
    CheckConstraint("country <> 'UZ'", name="foreign"),
    CheckConstraint(enum_check("comparison_unit", UNITS), name="comparison_unit"),
    CheckConstraint(enum_check("origin", ORIGINS), name="origin"),
    UniqueConstraint("definition_sha256", name="uq_product_matches_definition_sha256"),
    Index("ix_product_matches_product_id", "product_id"),
    schema="intl",
)

# Review history: the newest row per match is its status. Curated decisions come from the reviewed definition file
# (decided_by NULL, origin curated); analysts decide through POST /intl/matches/{id}/decisions (entities.review).
match_decisions = Table(
    "match_decisions",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "match_id",
        UUID(as_uuid=True),
        ForeignKey("intl.product_matches.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("decision", Text, nullable=False),
    Column("reason_uz", Text, nullable=False),
    Column("origin", Text, nullable=False),
    Column("decided_by", UUID(as_uuid=True), ForeignKey("iam.users.id"), nullable=True),
    _at("at"),
    CheckConstraint(enum_check("decision", STATUSES), name="decision"),
    CheckConstraint(enum_check("origin", ORIGINS), name="origin"),
    CheckConstraint("origin = 'curated' OR decided_by IS NOT NULL", name="analyst_named"),
    Index("ix_match_decisions_match_id_at", "match_id", "at"),
    schema="intl",
)

# VAT rate of a country with its legal source. A rate that could not be verified is kept with rate NULL and status
# not_verified, so the benchmark states it rather than assuming one.
vat_rates = Table(
    "vat_rates",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("country", Text, nullable=False),
    Column("scope", Text, nullable=False),
    Column("rate", Numeric(6, 3), nullable=True),
    Column("product_ids", JSONB, nullable=False),
    Column("effective_from", Date, nullable=True),
    Column("status", Text, nullable=False),
    Column("legal_reference", Text, nullable=False),
    Column("source_url", Text, nullable=True),
    Column("quote", Text, nullable=True),
    Column("document_sha256", Text, nullable=True),
    Column("retrieved_on", Date, nullable=True),
    Column("note_uz", Text, nullable=False),
    Column("content_sha256", Text, nullable=False),
    _at(),
    CheckConstraint(enum_check("country", COUNTRIES), name="country"),
    CheckConstraint(enum_check("scope", VAT_SCOPES), name="scope"),
    CheckConstraint(enum_check("status", REFERENCE_STATUSES), name="status"),
    CheckConstraint("(status = 'verified') = (rate IS NOT NULL)", name="verified_rate"),
    CheckConstraint(
        "status <> 'verified' OR (source_url IS NOT NULL AND quote IS NOT NULL)", name="evidence"
    ),
    UniqueConstraint("content_sha256", name="uq_vat_rates_content_sha256"),
    schema="intl",
)

# PPP conversion factors (LCU per international $, households' final consumption) as published, with the document's
# sha256; one row per country and year of one published document.
ppp_factors = Table(
    "ppp_factors",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("country", Text, nullable=False),
    Column("year", Integer, nullable=False),
    Column("value", Double, nullable=False),
    Column("indicator_id", Text, nullable=False),
    Column("indicator_label", Text, nullable=False),
    Column("source_url", Text, nullable=False),
    Column("document_name", Text, nullable=False),
    Column("document_sha256", Text, nullable=False),
    Column("retrieved_on", Date, nullable=False),
    Column("note_uz", Text, nullable=False),
    _at(),
    CheckConstraint(enum_check("country", COUNTRIES), name="country"),
    CheckConstraint("value > 0", name="positive"),
    UniqueConstraint("document_sha256", "country", "year", name="uq_ppp_factors_document_country_year"),
    schema="intl",
)
