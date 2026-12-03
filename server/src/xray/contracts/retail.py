"""Retail market data intelligence (directive 09 §6; decision 40: session fiscal, module `xray.modules.retail`).

One product catalogue exists (session data's `xray.modules.sources.products`). Retail adds what a retailer calls a
product (source SKU, GTIN, brand, original description, package) and the relationships that tie it to the catalogue.
Nothing here is collected from the web: no Uzbek retail source documents an API or feed, and none has given
permission (data/reference/SOURCES.md, "Retail sources evaluated"). Observations come from authorized retailer
exports uploaded by an analyst (`retail_export v1`, class observed_authorized) and from the labelled synthetic demo
(`demo_retail`, class synthetic_evaluation, decision 53). A collector is added only after the user confirms a source.

Endpoints (/api/v1/retail):
  GET  /contract                         RetailContractOut (the retail_export v1 columns)       market.read
  POST /imports                          multipart file (+ listing_complete) -> RetailRunOut       sources.manage
  GET  /runs                             list[RetailRunOut]                                       market.read
  GET  /products?relation=&q=&limit=&offset=   Page[SourceProductOut]                            market.read
  GET  /identity/queue                   ReviewQueueOut (proposed links and unresolved products)  market.read
  POST /identity/links                   ManualLinkIn -> IdentityLinkOut (analyst link, audited)  entities.review
  POST /identity/links/{id}/decisions    LinkDecisionIn -> IdentityLinkOut (audited)              entities.review
  GET  /identity/precision               PrecisionOut (reviewed proposals per method)             market.read
  Snapshot analytics, one dataset per call (retail_authorized_export | demo_retail), AnalyticResult:
  GET  /overview, /history, /availability, /promotions, /substitutes, /identity/links

Rules that bind every implementation:
  * Identity (lead, binding for §6). EXACT_PRODUCT_MATCH needs the same GTIN with a valid GS1 check digit, outside
    the restricted-circulation ranges (in-store and variable-measure numbers are not global). COMPARABLE_UNIT_PRICE is
    a confirmed link from a source product to a catalogue product with a normalizable package. Without one, the
    product is UNRESOLVED_MATCH: it enters the review queue and stays out of every price series. Names that look
    alike never merge products; different package sizes are different products.
  * Availability. A failed or refused request is COLLECTION_FAILED, never UNAVAILABLE or NOT_LISTED. NOT_LISTED is
    derived only from a complete listing; a partial listing gives UNKNOWN. Online availability is what the source
    lists, never verified physical inventory. Every attempt (run) is stored, failed ones included.
  * Prices. A chain-level catalogue price is the chain's, never copied to its branches. Listed shelf prices
    (retail_shelf) are not executed transaction prices (receipt_line). History starts at the first collection; no
    missing day is filled.
  * Promotion and substitution signals are leads for review, never findings. Similarity is not established
    substitution, and no elasticity is derived from product text.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field

from xray.core.schemas import ApiModel

RETAIL_SOURCE = "retail_export"
RETAIL_DATASET = "retail_authorized_export"
DEMO_DATASET = "demo_retail"
DATASETS = (RETAIL_DATASET, DEMO_DATASET)
FORMAT_VERSION = "retail_export v1"

RelationType = Literal[
    "EXACT_PRODUCT_MATCH",
    "COMPARABLE_UNIT_PRICE",
    "CATEGORY_ALTERNATIVE",
    "POTENTIAL_SUBSTITUTE",
    "UNRESOLVED_MATCH",
]
RELATION_TYPES: tuple[str, ...] = (
    "EXACT_PRODUCT_MATCH", "COMPARABLE_UNIT_PRICE", "CATEGORY_ALTERNATIVE", "POTENTIAL_SUBSTITUTE", "UNRESOLVED_MATCH"
)  # fmt: skip
AvailabilityStatus = Literal[
    "AVAILABLE", "UNAVAILABLE", "LIMITED_AVAILABILITY", "NOT_LISTED", "UNKNOWN", "COLLECTION_FAILED"
]
AVAILABILITY_STATES: tuple[str, ...] = (
    "AVAILABLE", "UNAVAILABLE", "LIMITED_AVAILABILITY", "NOT_LISTED", "UNKNOWN", "COLLECTION_FAILED"
)  # fmt: skip
# The states a source states for a listed product; the other three are derived from the run (stated: never).
STATED_AVAILABILITY: tuple[str, ...] = ("AVAILABLE", "UNAVAILABLE", "LIMITED_AVAILABILITY", "UNKNOWN")
AvailabilityBasis = Literal["stated", "complete_listing", "partial_listing", "failed_run"]
PromotionStatus = Literal["promotion", "regular", "unknown"]
GeographicScope = Literal["branch", "chain", "region"]
QualityStatus = Literal["accepted", "accepted_with_limitations", "excluded"]
RunStatus = Literal["complete", "partial", "failed"]
RunOrigin = Literal["upload", "collector", "demo"]
LinkStatus = Literal["proposed", "confirmed", "rejected"]
# How a link was made: the GTIN itself, the deterministic attribute rules (catalogue term + package + unit), a
# similarity candidate (only where the rules are insufficient; always reviewed), an analyst, or the demo's seed.
MatchMethod = Literal["gtin", "attribute_rules", "fuzzy_name", "analyst", "demo_seed"]
GtinStatus = Literal["valid", "invalid_check_digit", "restricted_circulation", "malformed", "missing"]
TargetKind = Literal["gtin", "catalogue_product", "source_product"]
DataOrigin = Literal["authorized_export", "public_web", "demo"]


class RowErrorOut(ApiModel):
    line: int
    code: str
    message_uz: str


class RetailRunOut(ApiModel):
    """One collection attempt: an uploaded export (or, later, a collector run). Failed attempts are stored too."""

    id: str
    source_id: str
    dataset_id: str
    retailer_id: str | None
    origin: RunOrigin
    file_name: str | None
    file_sha256: str | None
    run_date: date | None
    status: RunStatus
    listing_complete: bool
    expected_items: int | None
    collected_items: int
    rejected_rows: int
    schema_changed: bool
    failure_reason: str | None
    errors: list[RowErrorOut] = Field(default_factory=list)  # the first errors, by line
    submitted_by: str | None
    created_at: datetime
    dry_run: bool = False  # a judge persona's upload (decision 51): validated, nothing stored
    note_uz: str | None = None


class LinkDecisionOut(ApiModel):
    decision: Literal["confirm", "reject"]
    reason: str
    decided_by: str
    decided_at: datetime


class IdentityLinkOut(ApiModel):
    id: str
    source_product_id: str
    relation: RelationType
    target_kind: TargetKind
    target_id: str
    product_id: str | None
    norm_unit: str | None
    method: MatchMethod
    score: float | None  # the similarity of a fuzzy candidate; None for deterministic methods
    evidence: dict[str, Any]
    status: LinkStatus
    history: list[LinkDecisionOut] = Field(
        default_factory=list
    )  # oldest first; the newest decision is the status
    created_at: datetime


class SourceProductOut(ApiModel):
    id: str
    source_id: str
    retailer_id: str
    source_sku: str
    gtin: str | None
    gtin_status: GtinStatus
    brand: str | None
    product_name: str  # the source's own description, verbatim
    name_script: Literal["latin", "cyrillic", "mixed", "none"]
    package_quantity: str | None  # decimal as text
    package_unit: str | None
    norm_unit: str | None  # t | l | pcs, when the package normalizes
    relation: (
        RelationType  # the effective relation: EXACT_PRODUCT_MATCH, COMPARABLE_UNIT_PRICE or UNRESOLVED_MATCH
    )
    product_id: str | None
    identity_id: str | None  # gtin:<GTIN> or sku:<source>:<retailer>:<sku>, once resolved
    links: list[IdentityLinkOut] = Field(default_factory=list)
    first_seen: date | None
    last_seen: date | None


class ReviewItemOut(ApiModel):
    product: SourceProductOut
    candidates: list[IdentityLinkOut]  # proposed links, best first
    why_uz: str


class ReviewQueueOut(ApiModel):
    items: list[ReviewItemOut]
    total: int
    note_uz: str


class LinkDecisionIn(ApiModel):
    decision: Literal["confirm", "reject"]
    reason: str = Field(min_length=3, max_length=500)


class ManualLinkIn(ApiModel):
    """An analyst states the catalogue product of a source product (COMPARABLE_UNIT_PRICE, confirmed at once)."""

    source_product_id: str
    product_id: str
    reason: str = Field(min_length=3, max_length=500)


class CatalogueProductOut(ApiModel):
    """A product of the one catalogue (xray-data's `xray.modules.sources.products`)."""

    product_id: str
    uz: str
    ru: str
    group: str


class MethodPrecisionOut(ApiModel):
    method: MatchMethod
    reviewed: int
    confirmed: int
    rejected: int
    precision: float | None  # confirmed / reviewed; None until something was reviewed
    ci_low: float | None  # Wilson 95% interval
    ci_high: float | None
    note_uz: str


class PrecisionOut(ApiModel):
    methods: list[MethodPrecisionOut]
    note_uz: str


class ContractColumnOut(ApiModel):
    name: str
    required: bool
    type: str
    description_uz: str
    values: list[str] = Field(default_factory=list)


class RetailContractOut(ApiModel):
    format_version: str
    encoding: str
    columns: list[ContractColumnOut]
    rules_uz: list[str]


# ------------------------------------------------------------------------------------------------ snapshot (DuckDB)
# Schema `retail` of the analytical snapshot (registered in warehouse/contract.py by the lead; the legacy AI-11 tables
# retail.observations and retail.quality are not written). Written by xray.modules.retail.snapshot.write (the builder
# hook) and, for demo_retail, by the demo generator through the same function. Prices that enter series are also
# written to obs.price_observations (price_type retail_shelf, promo yes | no | unknown), so Market DNA, surveillance
# and the hypothesis engine read them where they read every price. Conventions as in warehouse/contract.py.
RETAIL_SNAPSHOT_SCHEMA = "retail"
RETAIL_SNAPSHOT_DDL: tuple[str, ...] = (
    # Every attempt: an upload, a collector run, or a demo run. status complete | partial | failed.
    """CREATE TABLE retail.collection_runs (dataset_id VARCHAR NOT NULL, run_id VARCHAR NOT NULL,
        source_id VARCHAR NOT NULL, retailer_id VARCHAR NOT NULL, origin VARCHAR NOT NULL, run_date DATE NOT NULL,
        status VARCHAR NOT NULL, listing_complete BOOLEAN NOT NULL, expected_items INTEGER,
        collected_items INTEGER NOT NULL, schema_changed BOOLEAN NOT NULL, failure_reason VARCHAR,
        _file_id VARCHAR, PRIMARY KEY (dataset_id, run_id))""",
    # One row per source product (a retailer's SKU with its identifiers as delivered). relation is the effective
    # identity: EXACT_PRODUCT_MATCH (identity gtin:<GTIN>), COMPARABLE_UNIT_PRICE (identity sku:...), or
    # UNRESOLVED_MATCH (no product_key; never in a series).
    """CREATE TABLE retail.source_products (dataset_id VARCHAR NOT NULL, source_product_id VARCHAR NOT NULL,
        source_id VARCHAR NOT NULL, retailer_id VARCHAR NOT NULL, source_sku VARCHAR NOT NULL, gtin VARCHAR,
        gtin_status VARCHAR NOT NULL, brand VARCHAR, product_name VARCHAR NOT NULL, name_script VARCHAR NOT NULL,
        package_quantity DECIMAL(18,3), package_unit VARCHAR, norm_unit VARCHAR, norm_quantity DECIMAL(24,9),
        relation VARCHAR NOT NULL, identity_id VARCHAR, product_id VARCHAR, product_key VARCHAR,
        PRIMARY KEY (dataset_id, source_product_id))""",
    # One row per (run, source product, branch): the canonical observation of directive 09 §6.2. Rows without a
    # price are availability evidence (availability_basis complete_listing | partial_listing | failed_run are
    # derived from the run, never stated by the source). in_series: the row's price is in obs.price_observations.
    """CREATE TABLE retail.listings (dataset_id VARCHAR NOT NULL, data_class VARCHAR NOT NULL,
        observation_id VARCHAR NOT NULL, run_id VARCHAR NOT NULL, source_product_id VARCHAR NOT NULL,
        retailer_id VARCHAR NOT NULL, owner_id VARCHAR, branch_id VARCHAR, entity_id VARCHAR NOT NULL,
        geographic_scope VARCHAR NOT NULL, region_id VARCHAR, obs_date DATE NOT NULL, observed_at TIMESTAMPTZ,
        collected_at TIMESTAMPTZ, regular_price DECIMAL(18,2), promotional_price DECIMAL(18,2),
        shelf_price DECIMAL(18,2), unit_price DOUBLE, currency VARCHAR NOT NULL, promotion_status VARCHAR NOT NULL,
        promotion_start DATE, promotion_end DATE, availability_status VARCHAR NOT NULL,
        availability_basis VARCHAR NOT NULL, quality_status VARCHAR NOT NULL, quality_note VARCHAR,
        source_reference VARCHAR, data_origin VARCHAR NOT NULL, in_series BOOLEAN NOT NULL, _file_id VARCHAR,
        _line BIGINT, PRIMARY KEY (dataset_id, observation_id))""",
    # The identity links as of the build: every proposal with its newest decision.
    """CREATE TABLE retail.identity_links (dataset_id VARCHAR NOT NULL, link_id VARCHAR NOT NULL,
        source_product_id VARCHAR NOT NULL, relation VARCHAR NOT NULL, target_kind VARCHAR NOT NULL,
        target_id VARCHAR NOT NULL, product_id VARCHAR, norm_unit VARCHAR, method VARCHAR NOT NULL, score DOUBLE,
        status VARCHAR NOT NULL, evidence JSON NOT NULL, decided_at TIMESTAMPTZ,
        PRIMARY KEY (dataset_id, link_id))""",
    # Catalogue-level relationships: CATEGORY_ALTERNATIVE (the same catalogue product and unit, another exact
    # identity) is derived; POTENTIAL_SUBSTITUTE pairs are curated with their stated basis. empirical is false: no
    # consumer substitution has been established from data.
    """CREATE TABLE retail.substitutes (dataset_id VARCHAR NOT NULL, relation VARCHAR NOT NULL,
        a_id VARCHAR NOT NULL, b_id VARCHAR NOT NULL, product_id_a VARCHAR NOT NULL, product_id_b VARCHAR NOT NULL,
        norm_unit VARCHAR NOT NULL, basis_uz VARCHAR NOT NULL, empirical BOOLEAN NOT NULL,
        PRIMARY KEY (dataset_id, relation, a_id, b_id))""",
)


def retail_snapshot_tables() -> list[str]:
    return [s.split("(", 1)[0].replace("CREATE TABLE", "").strip() for s in RETAIL_SNAPSHOT_DDL]
