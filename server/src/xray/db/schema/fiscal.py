"""Fiscal receipt canonical model (proposed internal fields, not confirmed Soliq API fields).

Concepts are kept apart on purpose:
  receipt           one fiscal document; identity resolved deterministically from fiscal sign, terminal and number
  observation       each time a source delivered that receipt (re-deliveries never multiply the receipt)
  line              a product line inside the receipt (several products in one receipt are not duplicates)
  cashback claim    a consumer's registration of a receipt; not a transaction, never multiplies the observation
  correction/refund events linked to the original receipt
  verification      an authenticity check against an authority, with its result
  integrity signal  a deterministic validation failure or a statistical anomaly, with reason code and model version
  reliability state the analytical eligibility of the receipt, changed only through recorded transitions

Personal data is minimised: claimants are keyed pseudonyms, no names, phones, card or national identifiers."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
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

from xray.db.metadata import metadata
from xray.db.types import MONEY, QTY, enum_check

RELIABILITY_STATES = (
    "verified",
    "accepted",
    "accepted_with_limitations",
    "pending_verification",
    "quarantined",
    "corrected",
    "reversed",
    "rejected",
)
# States whose line items enter market analytics by default. `accepted_with_limitations` enters with a flag so the
# sensitivity view can show results with and without it.
ELIGIBLE_STATES = ("verified", "accepted", "accepted_with_limitations")
RECEIPT_KINDS = ("sale", "refund", "correction", "advance", "credit")
CLAIM_STATUSES = ("submitted", "approved", "rejected", "paid", "reversed")
VERIFICATION_RESULTS = ("valid", "invalid", "not_found", "error", "not_available")

# A sole proprietor's (YATT) TIN is a personal ID (JSHSHIR): only its keyed hash is stored, and this flag says which.
SELLER_KINDS = ("legal_entity", "individual_entrepreneur", "unknown")

merchants = Table(
    "merchants",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", Text, nullable=False),
    Column("tin_pseudonym", Text, nullable=False),
    Column("seller_kind", Text, nullable=False, server_default=text("'unknown'")),
    Column(
        "display_name", Text
    ),  # legal-entity name when the source provides it; never a natural person's name
    Column("legal_entity_id", UUID(as_uuid=True), ForeignKey("ref.legal_entities.id")),
    Column("region_id", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("source_id", "tin_pseudonym"),
    CheckConstraint(enum_check("seller_kind", SELLER_KINDS), name="seller_kind"),
    schema="fiscal",
)

merchant_branches = Table(
    "merchant_branches",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("merchant_id", UUID(as_uuid=True), ForeignKey("fiscal.merchants.id"), nullable=False),
    Column("branch_code", Text, nullable=False),
    Column("name", Text),
    Column("region_id", Text),
    Column("district", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("merchant_id", "branch_code"),
    schema="fiscal",
)

receipts = Table(
    "receipts",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", Text, nullable=False),
    Column("identity_key", Text, nullable=False),  # stable hash of (fiscal module, terminal, receipt number)
    Column("fiscal_sign", Text),
    Column("terminal_id", Text),
    Column("receipt_number", Text),
    Column("receipt_kind", Text, nullable=False, server_default=text("'sale'")),
    Column("purchased_at", DateTime(timezone=True), nullable=False),
    Column("merchant_id", UUID(as_uuid=True), ForeignKey("fiscal.merchants.id"), nullable=False),
    Column("branch_id", UUID(as_uuid=True), ForeignKey("fiscal.merchant_branches.id")),
    Column("currency", Text, nullable=False, server_default=text("'UZS'")),
    Column("total_amount", MONEY, nullable=False),
    Column("discount_amount", MONEY, nullable=False, server_default=text("0")),
    Column("vat_amount", MONEY),
    Column("payload_hash", Text, nullable=False),  # hash of the canonical content; a change means a conflict
    Column("observation_count", Integer, nullable=False, server_default=text("1")),
    Column("first_seen_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("last_seen_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("reliability_state", Text, nullable=False, server_default=text("'pending_verification'")),
    Column("reliability_reason", Text),
    Column("eligible_for_analytics", Boolean, nullable=False, server_default=text("false")),
    Column("verification_status", Text, nullable=False, server_default=text("'not_available'")),
    Column("version", Integer, nullable=False, server_default=text("1")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("source_id", "identity_key"),
    CheckConstraint(enum_check("reliability_state", RELIABILITY_STATES), name="reliability_state"),
    CheckConstraint(enum_check("receipt_kind", RECEIPT_KINDS), name="receipt_kind"),
    CheckConstraint(enum_check("verification_status", VERIFICATION_RESULTS), name="verification_status"),
    Index("ix_receipts_purchased_at", "purchased_at"),
    Index("ix_receipts_merchant_id_purchased_at", "merchant_id", "purchased_at"),
    Index("ix_receipts_reliability_state", "reliability_state"),
    schema="fiscal",
)

receipt_observations = Table(
    "receipt_observations",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id", ondelete="CASCADE"), nullable=False
    ),
    Column("ingestion_run_id", UUID(as_uuid=True), ForeignKey("src.ingestion_runs.id"), nullable=False),
    Column("source_file_id", UUID(as_uuid=True), ForeignKey("src.source_files.id")),
    Column("record_ref", Text, nullable=False),  # line number / record key in the delivered file
    Column("payload_hash", Text, nullable=False),
    Column("raw", JSONB, nullable=False),  # the source record after redaction of personal fields
    Column("observed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("receipt_id", "source_file_id", "record_ref"),
    schema="fiscal",
)

receipt_lines = Table(
    "receipt_lines",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id", ondelete="CASCADE"), nullable=False
    ),
    Column("line_no", Integer, nullable=False),
    Column("classification_code", Text),  # MXIK/IKPU product and service code when present (proposed field)
    Column("gtin", Text),
    Column("product_name", Text, nullable=False),
    Column("product_key", Text),  # resolved comparable product, null until resolved
    Column("quantity", QTY, nullable=False),
    Column("unit", Text, nullable=False),
    Column("unit_price", MONEY, nullable=False),
    Column("line_total", MONEY, nullable=False),
    Column("discount", MONEY, nullable=False, server_default=text("0")),
    Column("vat_rate", Numeric(5, 2)),
    # "Komitent STIRi" on commission goods (the seller is not the owner), keyed like the merchant TIN.
    Column("committent_pseudonym", Text),
    UniqueConstraint("receipt_id", "line_no"),
    Index("ix_receipt_lines_product_key", "product_key"),
    Index("ix_receipt_lines_classification_code", "classification_code"),
    schema="fiscal",
)

cashback_claims = Table(
    "cashback_claims",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", Text, nullable=False),
    Column("claim_ref", Text, nullable=False),
    Column("receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id"), nullable=False),
    Column("claimant_pseudonym", Text, nullable=False),
    Column("claimed_at", DateTime(timezone=True), nullable=False),
    Column("channel", Text),
    Column("status", Text, nullable=False),
    Column("status_reason", Text),
    Column("status_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("source_id", "claim_ref"),
    CheckConstraint(enum_check("status", CLAIM_STATUSES), name="status"),
    Index("ix_cashback_claims_receipt_id", "receipt_id"),
    Index("ix_cashback_claims_claimant_pseudonym", "claimant_pseudonym"),
    schema="fiscal",
)

corrections = Table(
    "corrections",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("original_receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id"), nullable=False),
    Column("correcting_receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id"), nullable=False),
    Column("kind", Text, nullable=False),  # amount | items | cancellation
    Column("recorded_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("original_receipt_id", "correcting_receipt_id"),
    schema="fiscal",
)

refunds = Table(
    "refunds",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id"), nullable=False),
    Column("refund_receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id")),
    Column("amount", MONEY, nullable=False),
    Column("refunded_at", DateTime(timezone=True), nullable=False),
    Column("reason", Text),
    Index("ix_refunds_receipt_id", "receipt_id"),
    schema="fiscal",
)

verifications = Table(
    "verifications",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id", ondelete="CASCADE"), nullable=False
    ),
    Column("method", Text, nullable=False),  # authority_lookup | fiscal_sign_check | manual
    Column("result", Text, nullable=False),
    Column("authority", Text),
    Column("checked_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("details", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(enum_check("result", VERIFICATION_RESULTS), name="result"),
    schema="fiscal",
)

integrity_rules = Table(
    "integrity_rules",
    metadata,
    Column("rule_id", Text, primary_key=True),
    Column("version", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("signal_class", Text, nullable=False),
    Column("severity", Text, nullable=False),
    Column("params", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("enabled", Boolean, nullable=False, server_default=text("true")),
    schema="fiscal",
)

SIGNAL_CLASSES = ("validation_failure", "consistency_conflict", "statistical_anomaly")
SEVERITIES = ("info", "low", "medium", "high")

integrity_signals = Table(
    "integrity_signals",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id", ondelete="CASCADE"), nullable=False
    ),
    Column("line_id", UUID(as_uuid=True), ForeignKey("fiscal.receipt_lines.id", ondelete="CASCADE")),
    Column("rule_id", Text, ForeignKey("fiscal.integrity_rules.rule_id"), nullable=False),
    Column("signal_class", Text, nullable=False),
    Column("severity", Text, nullable=False),
    Column("reason_code", Text, nullable=False),
    Column("details", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("model_version", Text, nullable=False),
    Column("run_id", UUID(as_uuid=True)),
    Column("resolved_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(enum_check("signal_class", SIGNAL_CLASSES), name="signal_class"),
    CheckConstraint(enum_check("severity", SEVERITIES), name="severity"),
    Index("ix_integrity_signals_receipt_id", "receipt_id"),
    Index("ix_integrity_signals_rule_id", "rule_id"),
    schema="fiscal",
)

reliability_history = Table(
    "reliability_history",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id", ondelete="CASCADE"), nullable=False
    ),
    Column("from_state", Text),
    Column("to_state", Text, nullable=False),
    Column("reason_code", Text, nullable=False),
    Column("rationale", Text),
    Column("actor_id", UUID(as_uuid=True)),  # null when the integrity engine made the transition
    Column("run_id", UUID(as_uuid=True)),
    Column("at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_reliability_history_receipt_id", "receipt_id"),
    schema="fiscal",
)

review_decisions = Table(
    "review_decisions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "receipt_id", UUID(as_uuid=True), ForeignKey("fiscal.receipts.id", ondelete="CASCADE"), nullable=False
    ),
    Column(
        "decision", Text, nullable=False
    ),  # accept | accept_with_limitations | quarantine | reject | restore
    Column("rationale", Text, nullable=False),
    Column("actor_id", UUID(as_uuid=True), nullable=False),
    Column("supersedes_id", UUID(as_uuid=True)),
    Column("at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(
        enum_check("decision", ("accept", "accept_with_limitations", "quarantine", "reject", "restore")),
        name="decision",
    ),
    Index("ix_review_decisions_receipt_id", "receipt_id"),
    schema="fiscal",
)
