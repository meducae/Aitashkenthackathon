"""API models of the fiscal module that contracts/fiscal.py does not define yet (lead decision 2026-12-02: kept here,
promoted to the contract when other modules compose them). Field names are snake_case; exact money is a decimal
string; quantities are decimal strings."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator

from xray.contracts.fiscal import ReceiptDetail
from xray.contracts.results import AnalyticResult
from xray.core.schemas import ApiModel, DecimalStr, Provenance


class ReceiptLinkIn(ApiModel):
    url: str = Field(min_length=10, max_length=600)


class ReceiptLinkOut(ApiModel):
    url: str  # normalised link: https, host, path and the known parameters only
    kind: Literal["check", "epi"]
    terminal_id: str
    receipt_number: str
    issued_raw: str
    issued_at: datetime | None  # read from `c` when it is a 14-digit timestamp; null otherwise
    fiscal_sign: str | None
    existing_receipt_id: (
        str | None
    )  # this receipt was already submitted (a re-submission adds an observation)


class ManualLineIn(ApiModel):
    """One line transcribed from the official receipt page. `confirmed` must be true: every line, including a line a
    pre-fill assistant proposes later, is confirmed by the analyst before it is stored."""

    line_no: int = Field(ge=1, le=500)
    product_name: str = Field(min_length=1, max_length=300)
    mxik_code: str | None = Field(default=None, max_length=40)
    gtin: str | None = Field(default=None, max_length=40)
    quantity: Decimal = Field(gt=0, max_digits=15, decimal_places=3)
    unit: str = Field(min_length=1, max_length=20)
    line_amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    line_discount: Decimal = Field(default=Decimal(0), ge=0, max_digits=16, decimal_places=2)
    vat_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    line_vat_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    committent_tin: str | None = Field(default=None, pattern=r"^(\d{9}|\d{14})$")
    product_id: str | None = Field(
        default=None, max_length=60
    )  # registry good this MXIK code is (analyst mapping)
    confirmed: bool


class ReceiptCheckIn(ApiModel):
    url: str = Field(min_length=10, max_length=600)
    fiscal_sign: str | None = Field(default=None, max_length=64)  # only when the link has no `s`
    purchased_at: datetime | None = None  # required when the link's `c` is not a readable timestamp
    receipt_kind: Literal["sale", "refund", "advance", "credit"] = "sale"
    merchant_tin: str = Field(pattern=r"^(\d{9}|\d{14})$")
    seller_kind: Literal["legal_entity", "individual_entrepreneur", "unknown"] = "unknown"
    branch_code: str | None = Field(default=None, max_length=60)
    region_id: str | None = Field(default=None, max_length=60)
    district: str | None = Field(default=None, max_length=120)
    total_amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    discount_amount: Decimal = Field(default=Decimal(0), ge=0, max_digits=16, decimal_places=2)
    vat_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    cash_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    card_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    other_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    lines: list[ManualLineIn] = Field(min_length=1, max_length=300)
    attested: bool  # the analyst opened the official page and the entered lines match it
    entry_method: Literal["manual"] = "manual"

    @field_validator("purchased_at")
    @classmethod
    def _aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("vaqt UTC siljishi bilan berilishi kerak")
        return value


class ReceiptCheckOut(ApiModel):
    receipt_id: str
    outcome: Literal["new", "duplicate", "conflict", "already_observed"]
    reliability_state: str
    signals: int
    mappings_created: int
    dry_run: bool = False  # a judge persona's submission (decision 51): evaluated in full, nothing kept
    note_uz: str | None = None


class ImportErrorOut(ApiModel):
    line: int | None  # None: an error of the whole file
    code: str
    message: str


class ImportOut(ApiModel):
    file_id: str
    sha256: str
    duplicate: bool
    job_id: str | None
    run_id: str | None
    # A judge persona's upload (decision 51) is a dry run: parsed in memory, validated by line, nothing stored and no
    # duplicate check against stored files (duplicate is then false by definition).
    dry_run: bool = False
    note_uz: str | None = None
    records: int | None = None
    receipts: int | None = None
    errors: list[ImportErrorOut] = Field(default_factory=list)


class FiscalSourceOut(ApiModel):
    """One input path: its data class and integration state, and the real counts in the operational store. Path
    `demo` is the synthetic sample (FiscalDemoOut.source), counted from the sample itself."""

    source_id: str
    path: Literal["authorized_export", "receipt_check", "demo"]
    dataset_id: str
    provenance: Provenance
    integration_state: str  # from src.sources (sources catalogue)
    integration_note: str | None
    label_uz: str
    limitation_uz: str
    receipts: int
    lines: int
    merchants: int
    by_state: dict[str, int]
    eligible_receipts: int
    first_purchase_at: datetime | None
    last_purchase_at: datetime | None
    last_received_at: datetime | None


class MxikMappingOut(ApiModel):
    code: str
    match: Literal["exact", "prefix"]
    product_id: str
    product_label_uz: str
    registries: list[str]  # exchange_listed (A), essential_goods (B)
    method: str  # manual | identifier
    status: str
    evidence: dict[str, object]
    lines: int  # receipt lines currently resolved through this mapping
    created_at: datetime


class RegistryGoodOut(ApiModel):
    product_id: str
    label_uz: str
    registries: list[str]
    mapped_codes: int
    lines: (
        int  # receipt lines resolved to this good, across both paths (counted per path in `lines_by_source`)
    )
    lines_by_source: dict[str, int]


class MxikOut(ApiModel):
    mappings: list[MxikMappingOut]
    goods: list[RegistryGoodOut]
    unmapped_codes: list[
        dict[str, object]
    ]  # codes on receipt lines with no mapping yet, with their line counts


class LineDetailOut(ApiModel):
    line_no: int
    classification_code: str | None
    gtin: str | None
    product_name: str
    product_key: str | None
    product_id: str | None
    quantity: DecimalStr
    unit: str
    unit_price: DecimalStr
    effective_unit_price: DecimalStr
    line_total: DecimalStr
    discount: DecimalStr
    vat_rate: DecimalStr | None
    committent: str | None  # keyed code (M-…), never a TIN


class ReceiptDetailOut(ReceiptDetail):
    """ReceiptDetail plus what the receipt screen shows: its dataset, the seller kind, the official receipt link (path
    b), the payments and lines with list and effective unit prices."""

    dataset_id: str
    seller_kind: str
    receipt_link: str | None
    payments: dict[str, DecimalStr | None]
    line_details: list[LineDetailOut]


class DemoGeneratorOut(ApiModel):
    generator_id: str
    version: str
    seed: int
    identifier_prefix: str  # every synthetic identifier starts with it
    note_uz: str


class FiscalDemoOut(ApiModel):
    """Namuna ma’lumot (decision 53): the synthetic receipt sample a path without receipts shows on /cheklar, class
    synthetic_evaluation throughout. Receipts are generated; their signals, states, integrity summary and price band
    are computed by the real engine and analytics (modules/fiscal/demo.py). Never stored, never mixed with observed
    receipts, never sent to the model provider."""

    generator: DemoGeneratorOut
    source: FiscalSourceOut
    receipts: list[ReceiptDetailOut]  # newest first, as the ledger lists
    integrity: AnalyticResult
    series: AnalyticResult
    sampling: AnalyticResult
    impact: AnalyticResult
