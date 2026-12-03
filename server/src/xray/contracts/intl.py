"""International price benchmark (directive 09 §6.7; README decisions 48, 52 and 53).

Owner: session intl (module `intl`). Drafted on session/intl; the lead reviews it at merge. Endpoints (/api/v1):

  GET  /intl/benchmarks                 IntlBenchmarkRequest -> IntlBenchmarkOut          market.read
  GET  /intl/matches                    IntlMatchListRequest -> list[ProductMatchOut]     market.read
  POST /intl/matches/{match_id}/decisions  MatchDecisionIn   -> ProductMatchOut           entities.review

What a benchmark is:
  * One comparison = one catalogue product, one month, one foreign country and city, one domestic series. It is a
    stepwise, reproducible adjustment table (`steps`): the published foreign price, its unit normalization, the official
    exchange rate over the same month, the VAT treatment, the domestic price through the canonical observations reader,
    the difference, and the price-level view from published purchasing power parities. Logistics and quality are
    stated caveats; they become adjustments only with data, and no such data is stored today.
  * A comparison is context, never a finding. A domestic price is never called excessive because a foreign price is
    lower (decision 48): no field, label or note carries a verdict, and `VERDICT_TERMS` rejects such words in every
    text this contract carries (labels, notes, limitations).
  * Both sides of one comparison have one data class. Verified foreign data (class `aggregated_observations`, an
    official statistics office's averages) is compared with an observed domestic series of the same class. Where no
    verified foreign data exists, the comparison runs wholly on the seeded demo dataset `intl_demo` (class
    `synthetic_evaluation`, `demo=true`, badge "Namuna ma’lumot"), whose domestic side, foreign side, exchange rates and
    price levels are generated together (decision 53, the lead's ruling of 2026-12-03). A demo price is never shown as a
    country's actual price, and an observed number never enters a demo comparison.
  * Products are matched only through reviewed match definitions (`intl.product_matches` with their decision history):
    an ambiguous match waits for review and is never made by name similarity. Units are converted only between kinds
    that agree (mass, volume, count); litres and kilograms are never converted into each other.
  * Wholesale is never compared with retail: both sides state their market type and must agree.

Money: exact amounts are Decimal (serialized as strings); ratios and percentages are floats.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from xray.contracts.analytics import StrictModel
from xray.contracts.results import MethodInfo
from xray.core.schemas import ApiModel, Provenance

# ------------------------------------------------------------------------------------------------ vocabularies
Country = Literal["UZ", "KZ", "KG", "RU", "TJ"]
ForeignCountry = Literal["KZ", "KG", "RU", "TJ"]
FOREIGN_COUNTRIES: tuple[str, ...] = ("KZ", "KG", "RU", "TJ")
COUNTRY_LABELS_UZ: dict[str, str] = {
    "UZ": "O‘zbekiston",
    "KZ": "Qozog‘iston",
    "KG": "Qirg‘iziston",
    "RU": "Rossiya",
    "TJ": "Tojikiston",
}
CURRENCIES: dict[str, str] = {"UZ": "UZS", "KZ": "KZT", "KG": "KGS", "RU": "RUB", "TJ": "TJS"}
# obs.factor_observations factor ids for UZS per one unit of a foreign currency (CBU official rates, session data).
FX_FACTORS: dict[str, str] = {"KZT": "kzt_uzs", "KGS": "kgs_uzs", "RUB": "rub_uzs", "TJS": "tjs_uzs"}

ComparisonUnit = Literal["kg", "l", "pcs"]
UnitKind = Literal["mass", "volume", "count"]
UNIT_KIND: dict[str, str] = {"kg": "mass", "l": "volume", "pcs": "count"}
UNIT_LABELS_UZ: dict[str, str] = {"kg": "kg", "l": "litr", "pcs": "dona"}
GeographyLevel = Literal["national", "city", "region"]
MarketType = Literal["retail", "wholesale"]
VatInclusion = Literal["stated_included", "stated_excluded", "not_stated"]
MatchStatus = Literal["approved", "needs_review", "rejected"]
MatchOrigin = Literal["curated", "analyst"]
StepKind = Literal[
    "source_price",  # the price as the source publishes it
    "unit_normalization",  # to the comparison unit (kg, l, pcs) from the stated unit
    "currency_conversion",  # official rate, mean over the observation month
    "vat",  # applied only when both sides state VAT inclusion and both rates are verified
    "comparison",  # difference and ratio, UZS per comparison unit
    "price_level",  # the same ratio after each country's published PPP (World Bank ICP), a separate view
    "geography",  # which city is paired with which, and why
    "logistics",  # caveat: no logistics cost data is stored
    "quality",  # caveat: specification differences the match states
]
StepStatus = Literal["applied", "not_applied", "caveat"]
Side = Literal["domestic", "foreign", "both"]
VatScope = Literal["standard", "reduced_food"]
ReferenceStatus = Literal["verified", "not_verified"]

DEMO_DATASET = "intl_demo"
DEMO_BADGE_UZ = "Namuna ma’lumot"
CONTEXT_NOTE_UZ = (
    "Taqqoslash kontekst uchun, xulosa emas: farqni logistika, sifat, soliq, bozor tuzilmasi, davr va mavsum farqlari "
    "ham tushuntirishi mumkin. Xorijiy narxning pastligi ichki narx haqida hukm chiqarish uchun asos bo‘lmaydi."
)
METHOD_ID = "intl.benchmark"
METHOD_VERSION = "1.0.0"

# Words that would turn a comparison into a verdict (decision 48). Matched as whole words or prefixes, case-insensitive,
# in Uzbek (Latin and Cyrillic), Russian and English. CONTEXT_NOTE_UZ is the one fixed sentence that names the rule.
VERDICT_TERMS = re.compile(
    r"(?<![\w‘’'])("
    r"haddan\s+tashqari|ortiqcha|asossiz|oshirib\s+yuborilgan|oshirilgan\s+narx|suiiste\w*|suiste\w*|"
    r"ҳаддан\s+ташқари|ортиқча|асоссиз|"
    r"завыш\w*|чрезмерн\w*|необоснованн\w*|злоупотреб\w*|"
    r"excessive\w*|overpric\w*|over-pric\w*|unjustif\w*|gouging|price\s+gouging|unfair\s+price\w*|"
    r"kartel\w*|cartel\w*|монопол\w*|monopol\w*|abus\w*|"
    r"probabilit\w*|ehtimol\w*|likelihood\w*|verdict\w*|hukm\s+qilin\w*"
    r")",
    re.IGNORECASE,
)


def verdict_free(text: str | None) -> str | None:
    """`text`, unless it carries a verdict term (ValueError)."""
    if text is None or text == CONTEXT_NOTE_UZ:
        return text
    match = VERDICT_TERMS.search(text)
    if match:
        raise ValueError(f"verdict term in benchmark text: {match.group(0)!r}")
    return text


# ------------------------------------------------------------------------------------------------ benchmarks
class IntlBenchmarkRequest(StrictModel):
    product_id: str = Field(min_length=1, max_length=64)  # a catalogue product id (norm.products)
    period: date | None = None  # any day of the month; None: the newest month that has both sides
    country: list[Country] = Field(
        default_factory=list, max_length=4
    )  # empty: every foreign country with data


class PriceSide(ApiModel):
    """One side of a comparison, as its source states it, and its price per comparison unit in its own currency."""

    side: Literal["domestic", "foreign"]
    data_class: Provenance
    demo: bool
    dataset_id: str
    dataset_label: str
    country: Country
    geography_id: str
    geography_label: str
    geography_level: GeographyLevel
    item_label: str  # the source's own label, verbatim
    product_key: str | None = None  # the domestic series' key (domestic side of an observed comparison)
    price_type: str  # average_market (official average of observed prices) | demo
    market_type: MarketType
    period: date  # the month's first day
    freq: Literal["month"]
    published_price: Decimal  # as published, per published unit
    published_unit: str  # the unit text as published, e.g. "в теңге за килограмм", "so‘m/t"
    currency: str
    price_per_unit: Decimal  # own currency per comparison unit
    observations: int
    observation_ids: list[str] = Field(default_factory=list, max_length=50)
    source_url: str | None = None
    source_file_id: str | None = None
    source_line: int | None = None
    vat_inclusion: VatInclusion


class AdjustmentStep(ApiModel):
    order: int = Field(ge=1)
    kind: StepKind
    side: Side
    status: StepStatus
    label_uz: str
    input_value: Decimal | None = None
    factor: Decimal | None = None  # output_value = input_value × factor (when both are given)
    output_value: Decimal | None = None
    unit: str | None = None  # the unit of output_value, e.g. "so‘m/kg", "KZT/kg", "%"
    source: str | None = None  # URL or document reference the factor comes from
    note_uz: str | None = None

    @model_validator(mode="after")
    def _no_verdict(self) -> AdjustmentStep:
        verdict_free(self.label_uz)
        verdict_free(self.note_uz)
        return self


class MatchRef(ApiModel):
    match_id: str
    status: MatchStatus
    origin: MatchOrigin
    basis_uz: str
    spec_notes: list[str] = Field(default_factory=list)
    decided_at: datetime | None = None

    @model_validator(mode="after")
    def _no_verdict(self) -> MatchRef:
        for text in (self.basis_uz, *self.spec_notes):
            verdict_free(text)
        return self


# ------------------------------------------------------------------------------------------------ quality (directive 11 §20)
# A comparison whose deviation is this large, or whose foreign price is published per pack, goes to the data-quality
# review (decision 69) before it is shown prominently. A flag is a request to check units, packs and specifications,
# never a reading of the market.
EXTREME_DEVIATION_PCT = 60.0
QualityCode = Literal["extreme_deviation", "stated_pack_unit"]


class QualityFlag(ApiModel):
    code: QualityCode
    message_uz: str

    @model_validator(mode="after")
    def _no_verdict(self) -> QualityFlag:
        verdict_free(self.message_uz)
        return self


class BenchmarkComparison(ApiModel):
    comparison_id: str  # sha256 prefix of the inputs: equal inputs, equal id
    data_class: Provenance
    demo: bool
    country: Country
    country_label_uz: str
    period: date
    comparison_unit: ComparisonUnit
    domestic: PriceSide
    foreign: PriceSide
    foreign_price_uzs: Decimal | None = (
        None  # foreign price per comparison unit converted at the month's mean rate
    )
    difference_uzs: Decimal | None = None  # domestic − foreign, so‘m per comparison unit
    difference_pct: float | None = None  # (domestic ÷ foreign − 1) × 100
    price_level_ratio: float | None = None  # (domestic ÷ PPP_UZ) ÷ (foreign ÷ PPP_country): a separate view
    eligible: bool
    reasons: list[str] = Field(default_factory=list)  # why a step could not be computed
    steps: list[AdjustmentStep]
    limitations: list[str] = Field(default_factory=list)
    match: MatchRef | None = None  # None for a demo comparison (generated per catalogue product)
    context_note_uz: str = CONTEXT_NOTE_UZ
    quality_flags: list[QualityFlag] = Field(
        default_factory=list
    )  # observed comparisons only (directive 11 §20)

    @model_validator(mode="after")
    def _one_class_no_verdict(self) -> BenchmarkComparison:
        if not (self.domestic.data_class == self.foreign.data_class == self.data_class):
            raise ValueError("both sides of a comparison must have the comparison's data class")
        if not (self.domestic.demo == self.foreign.demo == self.demo):
            raise ValueError("a comparison is demo on both sides or on neither")
        if self.demo and self.data_class != Provenance.synthetic_evaluation:
            raise ValueError("a demo comparison is synthetic_evaluation")
        if not self.demo and self.data_class in (
            Provenance.synthetic_evaluation,
            Provenance.simulation_output,
        ):
            raise ValueError("a comparison that is not demo is observed")
        if self.domestic.market_type != self.foreign.market_type:
            raise ValueError("wholesale is never compared with retail")
        if self.domestic.country != "UZ" or self.foreign.country == "UZ":
            raise ValueError("the domestic side is Uzbekistan and the foreign side is not")
        if self.domestic.period != self.foreign.period or self.period != self.domestic.period:
            raise ValueError("both sides of a comparison cover the same month")
        for text in self.limitations + self.reasons:
            verdict_free(text)
        return self


class PendingMatch(ApiModel):
    """A foreign item with verified data whose match to this product waits for review or was rejected."""

    match_id: str
    country: Country
    source_id: str
    foreign_item: str
    status: MatchStatus
    reason_uz: str

    @model_validator(mode="after")
    def _no_verdict(self) -> PendingMatch:
        verdict_free(self.reason_uz)
        return self


class IntlSourceInfo(ApiModel):
    dataset_id: str
    source_id: str
    label: str
    data_class: Provenance
    demo: bool
    attribution_uz: str
    source_url: str | None = None
    terms_url: str | None = None
    licence: str | None = None


class IntlBenchmarkOut(ApiModel):
    kind: Literal["intl.benchmark"] = "intl.benchmark"
    product_id: str
    product_label: str
    snapshot_id: str | None = None
    requested_period: date | None = None
    comparisons: list[BenchmarkComparison]
    pending_review: list[PendingMatch] = Field(default_factory=list)
    sources: list[IntlSourceInfo] = Field(default_factory=list)
    method: MethodInfo
    limitations: list[str] = Field(default_factory=list)
    computed_at: datetime

    @model_validator(mode="after")
    def _no_verdict(self) -> IntlBenchmarkOut:
        for text in (*self.limitations, *(m.reason_uz for m in self.pending_review)):
            verdict_free(text)
        return self


# ------------------------------------------------------------------------------------------------ deviation views
# Directive 11 (§7, §10, §12): the relative benchmark deviation, defined once. The overview gives one row per product
# for the market watch and the heatmap; the series gives the months of one product for the price chart's overlay.
DEVIATION_METRIC_ID = "intl.benchmark_deviation"
DEVIATION_DEFINITION_UZ = (
    "Nisbiy xalqaro farq: Toshkent shahridagi narx ÷ xorijiy shahardagi narx − 1, foizda. Xorijiy narx o‘sha oy rasmiy "
    "kurslarining o‘rtachasida so‘mga o‘tkaziladi; ikkala tomon bir oy, bir ma’lumot sinfi, chakana. Kontekst, xulosa emas."
)


class IntlOverviewRequest(StrictModel):
    period: date | None = None  # any day of the month; None: each product's newest month with both sides
    country: ForeignCountry = "KZ"  # one foreign country per view, so the rows share one scale
    geography_id: str | None = Field(default=None, max_length=64)  # None: the country's capital


class DeviationRow(ApiModel):
    product_id: str
    product_label: str
    comparison_unit: ComparisonUnit
    period: date
    country: ForeignCountry
    geography_id: str
    geography_label: str
    data_class: Provenance
    demo: bool
    domestic_price_uzs: Decimal  # so‘m per comparison unit
    foreign_price_uzs: Decimal | None = None  # so‘m per comparison unit at the month's mean official rate
    deviation_pct: float | None = None  # None when the month's rate is missing (eligible is false)
    eligible: bool
    reasons: list[str] = Field(default_factory=list)
    comparison_id: str
    dataset_ids: list[str]
    quality_flags: list[QualityFlag] = Field(default_factory=list)


class IntlOverviewOut(ApiModel):
    """Observed rows and demo rows are two groups: never ranked or coloured on one scale (decision 53, scope rule 5)."""

    kind: Literal["intl.benchmark_overview"] = "intl.benchmark_overview"
    metric_id: str = DEVIATION_METRIC_ID
    definition_uz: str = DEVIATION_DEFINITION_UZ
    unit: Literal["%"] = "%"
    country: ForeignCountry
    country_label_uz: str
    snapshot_id: str | None = None
    requested_period: date | None = None
    observed: list[DeviationRow] = Field(default_factory=list)
    demo: list[DeviationRow] = Field(default_factory=list)
    sources: list[IntlSourceInfo] = Field(default_factory=list)
    method: MethodInfo
    limitations: list[str] = Field(default_factory=list)
    computed_at: datetime

    @model_validator(mode="after")
    def _groups(self) -> IntlOverviewOut:
        if any(r.demo for r in self.observed) or not all(r.demo for r in self.demo):
            raise ValueError("observed and demo rows are separate groups")
        if any(r.country != self.country for r in (*self.observed, *self.demo)):
            raise ValueError("an overview covers one foreign country")
        for text in self.limitations:
            verdict_free(text)
        return self


class IntlSeriesRequest(StrictModel):
    product_id: str = Field(min_length=1, max_length=64)
    country: ForeignCountry = "KZ"
    geography_id: str | None = Field(default=None, max_length=64)  # None: the country's capital
    date_from: date | None = None
    date_to: date | None = None


class SeriesPoint(ApiModel):
    """One recorded month with both sides and the month's rate. A step series: nothing between months is implied."""

    model_config = ConfigDict(title="IntlSeriesPoint")  # the web types already have observations' SeriesPoint

    period: date
    domestic_price_uzs: Decimal
    foreign_price_local: Decimal  # own currency per comparison unit
    foreign_price_uzs: Decimal
    deviation_pct: float
    fx_uzs_per_unit: Decimal
    fx_rates: int | None = None  # how many daily rates the month's mean averages
    comparison_id: str
    quality_flags: list[QualityFlag] = Field(default_factory=list)


class OmittedPeriod(ApiModel):
    period: date
    reason_uz: str


class IntlSeriesOut(ApiModel):
    kind: Literal["intl.benchmark_series"] = "intl.benchmark_series"
    metric_id: str = DEVIATION_METRIC_ID
    definition_uz: str = DEVIATION_DEFINITION_UZ
    product_id: str
    product_label: str
    country: ForeignCountry
    country_label_uz: str
    geography_id: str | None = None
    geography_label: str | None = None
    comparison_unit: ComparisonUnit | None = None
    currency: str
    data_class: Provenance | None = None
    demo: bool = False
    freq: Literal["month"] = "month"
    points: list[SeriesPoint] = Field(default_factory=list)
    omitted: list[OmittedPeriod] = Field(
        default_factory=list
    )  # months of the source with no comparable figure
    sources: list[IntlSourceInfo] = Field(default_factory=list)
    method: MethodInfo
    limitations: list[str] = Field(default_factory=list)
    computed_at: datetime

    @model_validator(mode="after")
    def _no_verdict(self) -> IntlSeriesOut:
        for text in (*self.limitations, *(o.reason_uz for o in self.omitted)):
            verdict_free(text)
        return self


# ------------------------------------------------------------------------------------------------ match review
class IntlMatchListRequest(StrictModel):
    status: MatchStatus | None = None
    product_id: str | None = Field(default=None, max_length=64)
    source_id: str | None = Field(default=None, max_length=64)


class MatchDecisionIn(StrictModel):
    """An analyst's reason is shown with the match in every benchmark, so it is held to the same rule (422)."""

    decision: MatchStatus
    reason_uz: str = Field(min_length=10, max_length=2000)

    @model_validator(mode="after")
    def _no_verdict(self) -> MatchDecisionIn:
        verdict_free(self.reason_uz)
        return self


class MatchDecisionOut(ApiModel):
    decision: MatchStatus
    reason_uz: str
    origin: MatchOrigin
    decided_by: UUID | None = None
    at: datetime


class ProductMatchOut(ApiModel):
    match_id: UUID
    source_id: str
    country: Country
    foreign_item: str
    foreign_unit: str  # the unit as published
    product_id: str
    domestic_dataset_id: str
    domestic_spec_label: str  # the domestic series' own label (obs.price_observations.spec_label)
    domestic_price_type: str
    comparison_unit: ComparisonUnit
    basis_uz: str
    spec_notes: list[str]
    origin: MatchOrigin
    definition_sha256: str
    status: MatchStatus
    history: list[MatchDecisionOut]  # oldest first; the newest decision is the status
    created_at: datetime


# ------------------------------------------------------------------------------------------------ snapshot (DuckDB)
# Schema `intl` of the analytical snapshot. Written by xray.modules.intl.snapshot.write (the builder hook); registered
# in warehouse/contract.py by the lead. Conventions as in warehouse/contract.py: _file_id and _line are lineage.
INTL_SNAPSHOT_SCHEMA = "intl"
INTL_SNAPSHOT_DDL: tuple[str, ...] = (
    # One row per benchmark dataset: a verified source's files, or the generated demo dataset.
    """CREATE TABLE intl.datasets (dataset_id VARCHAR PRIMARY KEY, source_id VARCHAR NOT NULL, label VARCHAR NOT NULL,
        data_class VARCHAR NOT NULL, demo BOOLEAN NOT NULL, price_type VARCHAR NOT NULL, market_type VARCHAR NOT NULL,
        vat_inclusion VARCHAR NOT NULL, vat_basis VARCHAR NOT NULL, attribution VARCHAR NOT NULL, source_url VARCHAR,
        terms_url VARCHAR, licence VARCHAR, geographies JSON NOT NULL, notes JSON NOT NULL)""",
    # geographies: [{country, geography_id, label, level, role, reason}] the cities this dataset pairs with the
    # domestic city series (role capital | largest_city | domestic); nothing outside the list is compared.
    # One price as published. Foreign rows of verified sources carry no product_id: matching is in product_matches.
    # Demo rows carry product_id (generated per catalogue product) and include the domestic side (country UZ).
    """CREATE TABLE intl.price_observations (dataset_id VARCHAR NOT NULL, data_class VARCHAR NOT NULL,
        demo BOOLEAN NOT NULL, observation_id VARCHAR NOT NULL, country VARCHAR NOT NULL, geography_id VARCHAR NOT NULL,
        geography_label VARCHAR NOT NULL, geography_level VARCHAR NOT NULL, period DATE NOT NULL, freq VARCHAR NOT NULL,
        item VARCHAR NOT NULL, item_key VARCHAR NOT NULL, product_id VARCHAR, unit_label VARCHAR NOT NULL,
        unit_kind VARCHAR NOT NULL, unit_quantity DECIMAL(18,6) NOT NULL, comparison_unit VARCHAR NOT NULL,
        price DECIMAL(18,4) NOT NULL, currency VARCHAR NOT NULL, price_type VARCHAR NOT NULL,
        market_type VARCHAR NOT NULL, vat_inclusion VARCHAR NOT NULL, source_url VARCHAR, _file_id VARCHAR NOT NULL,
        _line BIGINT NOT NULL, PRIMARY KEY (dataset_id, observation_id))""",
    # price is per (unit_quantity × comparison_unit) as published: price ÷ unit_quantity is per comparison unit.
    # item_key: the published item text with whitespace collapsed and lower-cased; the match key.
    # Every match definition with its newest decision as of the build; domestic_product_key is resolved against
    # this snapshot's obs.price_observations (dataset, product_id, spec_label, price_type), NULL when absent.
    """CREATE TABLE intl.product_matches (match_id VARCHAR PRIMARY KEY, source_id VARCHAR NOT NULL,
        country VARCHAR NOT NULL, foreign_item VARCHAR NOT NULL, item_key VARCHAR NOT NULL, foreign_unit VARCHAR NOT NULL,
        product_id VARCHAR NOT NULL, domestic_dataset_id VARCHAR NOT NULL, domestic_spec_label VARCHAR NOT NULL,
        domestic_price_type VARCHAR NOT NULL, domestic_product_key VARCHAR, comparison_unit VARCHAR NOT NULL,
        status VARCHAR NOT NULL, origin VARCHAR NOT NULL, basis_uz VARCHAR NOT NULL, spec_notes JSON NOT NULL,
        decision_reason_uz VARCHAR NOT NULL, decided_at TIMESTAMPTZ NOT NULL, definition_sha256 VARCHAR NOT NULL)""",
    # The demo dataset's own exchange rates (UZS per unit). Observed comparisons read the official CBU rates from
    # obs.factor_observations (FX_FACTORS); demo and official rates are never mixed.
    """CREATE TABLE intl.fx_rates (dataset_id VARCHAR NOT NULL, rate_date DATE NOT NULL, currency VARCHAR NOT NULL,
        uzs_per_unit DECIMAL(18,6) NOT NULL, source_url VARCHAR, _file_id VARCHAR NOT NULL,
        PRIMARY KEY (dataset_id, rate_date, currency))""",
    # VAT rates by country with their legal source; status not_verified keeps the row with rate NULL.
    """CREATE TABLE intl.vat_rates (country VARCHAR NOT NULL, scope VARCHAR NOT NULL, rate DECIMAL(6,3),
        product_ids JSON NOT NULL, effective_from DATE, status VARCHAR NOT NULL, legal_reference VARCHAR NOT NULL,
        source_url VARCHAR, quote VARCHAR, document_sha256 VARCHAR, retrieved_on DATE, note_uz VARCHAR NOT NULL,
        PRIMARY KEY (country, scope))""",
    # Purchasing power parity conversion factors, households' final consumption (LCU per international $).
    """CREATE TABLE intl.ppp_factors (dataset_id VARCHAR NOT NULL, demo BOOLEAN NOT NULL, country VARCHAR NOT NULL,
        year INTEGER NOT NULL, value DOUBLE NOT NULL, indicator_id VARCHAR NOT NULL, indicator_label VARCHAR NOT NULL,
        source_url VARCHAR, document_sha256 VARCHAR, retrieved_on DATE, note_uz VARCHAR NOT NULL,
        PRIMARY KEY (dataset_id, country, year))""",
)


def intl_snapshot_tables() -> list[str]:
    return [s.split("(", 1)[0].replace("CREATE TABLE", "").strip() for s in INTL_SNAPSHOT_DDL]
