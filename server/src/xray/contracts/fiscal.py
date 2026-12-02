"""Fiscal receipt integrity API (wave 2). Tables: xray/db/schema/fiscal.py. Proposed internal fields, not confirmed
Soliq API fields. No live Soliq connection exists: the source shows `awaiting_authorization` and the exact missing
prerequisite. Authorized exports can be imported through the versioned file contract below.

Endpoints (/api/v1/fiscal):
  GET  /status                         FiscalStatus                      fiscal.read | sources.read
  GET  /contract                       FiscalContract (field definitions, mapping versions)
  POST /imports                        multipart file + mapping_version + provenance -> JobRef (202)    fiscal.import
  GET  /receipts?state=&merchant_id=&rule_id=&date_from=&date_to=&limit=&offset=  Page[ReceiptSummary] fiscal.read
  GET  /receipts/{id}                  ReceiptDetail                     fiscal.read
  POST /receipts/{id}/review           ReviewDecision -> ReceiptDetail   fiscal.review (audited)
  GET  /integrity/summary?date_from=&date_to=   AnalyticResult            fiscal.read
  GET  /merchants?sort=&limit=&offset= Page[MerchantQuality]             fiscal.read
  GET  /impact?product_key=&classification_code=&region_id=&date_from=&date_to=  AnalyticResult  fiscal.read
       (median and mean unit price for verified-only, eligible, and all observations; differences; excluded counts)
  GET  /sampling                       AnalyticResult (coverage of merchants, regions, categories; bias notes)
  POST /reprocess                      -> JobRef (re-run integrity rules after decisions)   fiscal.review

Rules that bind every implementation:
  * Identity: one receipt per (source, fiscal module/sign, terminal, receipt number); re-deliveries add observations.
  * A cashback claim is not a transaction and never multiplies a receipt. A rejected claim does not make a purchase
    fictitious. A valid receipt does not prove goods were sold. Claimants are pseudonyms; nobody is labelled fraudulent.
  * Deterministic validation failures (rule violations) and statistical anomalies are separate signal classes.
  * Reliability state changes only through recorded transitions (reliability_history), never silently.
  * Market analytics use eligible line items; /impact shows how exclusions change results.
  * Cashback-registered receipts are a selected sample: never extrapolate them to national volumes or market shares."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from xray.core.schemas import ApiModel, DecimalStr

ReliabilityState = Literal[
    "verified",
    "accepted",
    "accepted_with_limitations",
    "pending_verification",
    "quarantined",
    "corrected",
    "reversed",
    "rejected",
]


class FieldDefinition(ApiModel):
    name: str
    required: bool
    type: str  # string | integer | decimal | datetime | enum
    description_uz: str
    personal_data: bool = False  # never stored in clear; pseudonymised on import
    example: str | None = None


class MappingVersion(ApiModel):
    version: int
    status: Literal["draft", "active", "retired"]
    formats: list[Literal["csv", "jsonl"]]
    record_types: list[Literal["receipt", "line", "claim", "correction", "refund", "verification"]]
    fields: dict[str, list[FieldDefinition]]  # record type -> fields


class FiscalContract(ApiModel):
    note_uz: str
    mappings: list[MappingVersion]


class FiscalStatus(ApiModel):
    integration_state: str
    integration_note: str | None
    authorized_sources: list[str]
    receipts: int
    lines: int
    claims: int
    by_state: dict[str, int]
    last_import_at: datetime | None
    evaluation_data_loaded: bool  # isolated synthetic scenario, labelled everywhere


class ReceiptSummary(ApiModel):
    id: str
    purchased_at: datetime
    merchant: str
    branch: str | None
    region_id: str | None
    receipt_kind: str
    total_amount: DecimalStr
    reliability_state: ReliabilityState
    verification_status: str
    signal_count: int
    claim_count: int
    observation_count: int


class LineOut(ApiModel):
    line_no: int
    classification_code: str | None
    gtin: str | None
    product_name: str
    product_key: str | None
    quantity: Decimal
    unit: str
    unit_price: DecimalStr
    line_total: DecimalStr
    discount: DecimalStr


class ClaimOut(ApiModel):
    claim_ref: str
    claimant: str  # pseudonym only
    claimed_at: datetime
    status: str
    status_reason: str | None


class IntegritySignalOut(ApiModel):
    rule_id: str
    signal_class: Literal["validation_failure", "consistency_conflict", "statistical_anomaly"]
    severity: Literal["info", "low", "medium", "high"]
    reason_code: str
    details: dict[str, Any]
    model_version: str
    created_at: datetime
    resolved_at: datetime | None


class StateChangeOut(ApiModel):
    from_state: str | None
    to_state: str
    reason_code: str
    rationale: str | None
    actor: str | None  # display name, or null for the integrity engine
    at: datetime


class ReceiptDetail(ReceiptSummary):
    fiscal_sign: str | None
    terminal_id: str | None
    receipt_number: str | None
    discount_amount: DecimalStr
    vat_amount: DecimalStr | None
    lines: list[LineOut]
    claims: list[ClaimOut]
    corrections: list[dict[str, Any]]
    refunds: list[dict[str, Any]]
    verifications: list[dict[str, Any]]
    signals: list[IntegritySignalOut]
    history: list[StateChangeOut]
    provenance: str
    source_id: str


class ReviewDecision(ApiModel):
    decision: Literal["accept", "accept_with_limitations", "quarantine", "reject", "restore"]
    rationale: str = Field(min_length=5, max_length=4000)


class MerchantQuality(ApiModel):
    merchant_id: str
    merchant: str
    region_id: str | None
    receipts: int
    eligible_share: float
    quarantined: int
    rejected: int
    signals_by_class: dict[str, int]
    duplicate_claim_receipts: int
