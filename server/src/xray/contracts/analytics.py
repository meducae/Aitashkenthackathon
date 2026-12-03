"""Analytics service contract: the one place where market and screening calculations are exposed.

Each service is a plain function `fn(ctx: AnalyticsContext, req: <Request>) -> AnalyticResult` implemented in the
owning module (`xray.modules.market.service`, `xray.modules.screening.service`). The dashboard REST router and the AI
analyst tools both call these functions; neither re-implements a calculation. REST endpoints are GET with the
request model as query parameters (lists repeat the key: ?product_key=a&product_key=b).

SERVICES lists every service with its owner, path and request model. Owners implement exactly these names."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Any, Literal, Protocol

from pydantic import ConfigDict, Field

from xray.core.schemas import ApiModel

DEFAULT_DATASET = "uzex_registry_sample"


class Freq(StrEnum):
    day = "day"
    week = "week"
    month = "month"
    quarter = "quarter"


class PriceMeasure(StrEnum):
    unit_price = "unit_price"  # realized transaction price per normalized unit (UZS)
    start_price = "start_price"  # seller-posted auction start price per normalized unit (UZS)


class Reliability(StrEnum):
    eligible = "eligible"  # default: realized deals in accepted/accepted_with_limitations state
    # every realized deal except `rejected` (verified invalid), i.e. quarantined ones included (sensitivity comparison)
    all = "all"


class StrictModel(ApiModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True, populate_by_name=True)


class Scope(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    product_key: list[str] = Field(default_factory=list, max_length=10)
    region_id: list[str] = Field(default_factory=list, max_length=14)
    seller_inn: list[str] = Field(default_factory=list, max_length=50)
    date_from: date | None = None
    date_to: date | None = None
    reliability: Reliability = Reliability.eligible


# ------------------------------------------------------------------------------------------- discovery (market)


class ProductSearch(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    q: str = Field(default="", max_length=120)  # Uzbek Latin/Cyrillic, Russian or English; empty lists all
    limit: int = Field(default=20, ge=1, le=100)


class ProductResolve(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    text: str = Field(
        min_length=1, max_length=200
    )  # free text; ambiguous matches are returned, never guessed


class SellerSearch(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    q: str = Field(default="", max_length=120)
    product_key: str | None = None
    limit: int = Field(default=20, ge=1, le=100)


class RegionList(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    product_key: str | None = None


class CoverageRequest(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    product_key: str | None = None


# ------------------------------------------------------------------------------------------------ market


class OverviewRequest(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    date_from: date | None = None
    date_to: date | None = None
    top: int = Field(default=10, ge=3, le=30)


class ObservationsRequest(Scope):
    deal_id: list[str] = Field(default_factory=list, max_length=500)
    sort: Literal["date_desc", "date_asc", "price_desc", "price_asc", "amount_desc"] = "date_desc"
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class PriceHistoryRequest(Scope):
    freq: Freq = Freq.week
    measure: PriceMeasure = PriceMeasure.unit_price
    by: Literal["none", "seller", "region"] = "none"


class PriceChangesRequest(Scope):
    freq: Freq = Freq.month
    measure: PriceMeasure = PriceMeasure.unit_price
    # compare the first and last full periods of the window, or the explicit base/compare periods
    base_from: date | None = None
    base_to: date | None = None
    compare_from: date | None = None
    compare_to: date | None = None
    rank_products: bool = False  # True: rank all products in the dataset by verified change


class StatisticsRequest(Scope):
    measure: PriceMeasure = PriceMeasure.unit_price


class CompareProductsRequest(Scope):
    freq: Freq = Freq.month
    normalize: Literal["none", "index_100"] = "index_100"  # index to the first common period (units differ)


class CompareRegionsRequest(Scope):
    measure: PriceMeasure = PriceMeasure.unit_price


class CompareSellersRequest(Scope):
    measure: PriceMeasure = PriceMeasure.start_price
    min_deals: int = Field(default=5, ge=1, le=1000)


class VolumeRequest(Scope):
    freq: Freq = Freq.week


class DistributionRequest(Scope):
    measure: PriceMeasure = PriceMeasure.unit_price
    bins: int = Field(default=30, ge=5, le=100)
    by: Literal["none", "region", "seller"] = "none"


class DispersionRequest(Scope):
    freq: Freq = Freq.week


class ConcentrationRequest(Scope):
    basis: Literal["value", "quantity"] = "value"


class ComparePeriodsRequest(Scope):
    period_a_from: date
    period_a_to: date
    period_b_from: date
    period_b_to: date
    measure: PriceMeasure = PriceMeasure.unit_price


class ProductProfileRequest(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    product_key: str


class SellerProfileRequest(StrictModel):
    dataset_id: str = DEFAULT_DATASET
    seller_inn: str = Field(pattern=r"^\d{9}$")


# ---------------------------------------------------------------------------------------- statistical (screening)


class AnomalyRequest(Scope):
    measure: PriceMeasure = PriceMeasure.unit_price
    freq: Freq = Freq.week
    method: Literal["robust_z", "iqr", "rolling_mad"] = "rolling_mad"
    window: int = Field(default=26, ge=8, le=156)
    threshold: float = Field(default=3.5, ge=2.0, le=10.0)


class StructuralChangeRequest(Scope):
    measure: PriceMeasure = PriceMeasure.unit_price
    freq: Freq = Freq.week
    method: Literal["pelt", "cusum"] = "pelt"
    min_segment: int = Field(default=8, ge=3, le=52)


class SynchronizationRequest(Scope):
    measure: PriceMeasure = PriceMeasure.start_price
    min_move_pct: float = Field(default=3.0, ge=0.5, le=50.0)
    max_spread_pp: float = Field(default=2.0, ge=0.1, le=20.0)
    min_group: int = Field(default=3, ge=2, le=20)
    min_control: int = Field(default=3, ge=1, le=50)
    min_gap_pp: float = Field(default=3.0, ge=0.5, le=50.0)
    as_of: date | None = None  # directive 07: read only what was published by this date (dataset lags)


class ResidualCorrelationRequest(Scope):
    measure: PriceMeasure = PriceMeasure.start_price
    min_overlap: int = Field(default=26, ge=10, le=260)
    permutations: int = Field(default=499, ge=99, le=4999)
    fdr: float = Field(default=0.05, gt=0.0, le=0.2)
    as_of: date | None = None  # directive 07: read only what was published by this date (dataset lags)


class BenchmarkRequest(Scope):
    freq: Freq = Freq.month


class ParallelMovementsRequest(SynchronizationRequest):
    repeat_window_weeks: int = Field(default=8, ge=2, le=52)


class EconomicContextRequest(Scope):
    freq: Freq = Freq.month


class ShockIndicatorsRequest(Scope):
    freq: Freq = Freq.week
    min_move_pct: float = Field(default=3.0, ge=0.5, le=50.0)


class ForecastRequest(Scope):
    freq: Freq = Freq.month
    horizon: int = Field(default=3, ge=1, le=12)
    min_history: int = Field(default=24, ge=12, le=120)  # periods required before any forecast is produced


class ContaminationRequest(Scope):
    measure: PriceMeasure = PriceMeasure.unit_price
    freq: Freq = Freq.month


class LimitationsRequest(StrictModel):
    topic: Literal[
        "general",
        "fiscal_receipts",
        "retail_prices",
        "ownership",
        "regional_retail",
        "forecast",
        "concentration",
    ] = "general"
    dataset_id: str = DEFAULT_DATASET
    product_key: str | None = None


class MethodsRequest(StrictModel):
    method_id: str | None = None


class RollingIndicatorsRequest(StrictModel):
    dataset_id: str
    product_key: str
    price_type: str | None = None  # required when the product has several types (422 price_type_required)
    entity_id: str | None = None  # None: the dataset's market series
    freq: Literal["day", "week", "month"] | None = None  # None: the finest its source supports
    window: int = Field(default=4, ge=2, le=52)
    date_from: date | None = None
    date_to: date | None = None


# --------------------------------------------------------------------------------------------- service registry


class AnalyticsContext(Protocol):
    """Provided by xray.warehouse.access.AnalyticsContextImpl: a read-only DuckDB cursor on the current snapshot,
    the snapshot id, the caller and their permissions. Services never open their own connections."""

    snapshot_id: str
    user_id: str | None
    permissions: frozenset[str]

    def duck(self): ...  # duckdb.DuckDBPyConnection cursor (read-only)


@dataclass(frozen=True)
class ServiceSpec:
    name: str
    owner: Literal["market", "screening", "sources"]
    path: str  # GET path under /api/v1
    request: type[StrictModel]
    permission: str
    description: str


SERVICES: tuple[ServiceSpec, ...] = (
    ServiceSpec(
        "search_products",
        "market",
        "/products",
        ProductSearch,
        "market.read",
        "Comparable products (product_key) with coverage.",
    ),
    ServiceSpec(
        "resolve_product",
        "market",
        "/products/resolve",
        ProductResolve,
        "market.read",
        "Free text to product_key candidates with confidence; ambiguity is explicit.",
    ),
    ServiceSpec(
        "product_profile",
        "market",
        "/products/{product_key}",
        ProductProfileRequest,
        "market.read",
        "Product spec, naming variants, units, coverage, sellers, regions, key stats.",
    ),
    ServiceSpec(
        "search_sellers",
        "market",
        "/sellers",
        SellerSearch,
        "market.read",
        "Sellers by name or INN, optionally within a product.",
    ),
    ServiceSpec(
        "seller_profile",
        "market",
        "/sellers/{seller_inn}",
        SellerProfileRequest,
        "market.read",
        "Registry facts and derived observations for one seller.",
    ),
    ServiceSpec(
        "list_regions",
        "market",
        "/regions",
        RegionList,
        "market.read",
        "Regions with observations, optionally for one product.",
    ),
    ServiceSpec(
        "dataset_coverage",
        "market",
        "/coverage",
        CoverageRequest,
        "market.read",
        "Observation period, counts, sellers and gaps for a dataset or product.",
    ),
    ServiceSpec(
        "market_overview",
        "market",
        "/market/overview",
        OverviewRequest,
        "market.read",
        "Market activity, top movers, category performance, coverage.",
    ),
    ServiceSpec(
        "market_observations",
        "market",
        "/market/observations",
        ObservationsRequest,
        "market.read",
        "Deal-level rows with lineage (file, line).",
    ),
    ServiceSpec(
        "price_history",
        "market",
        "/market/price-history",
        PriceHistoryRequest,
        "market.read",
        "Median, quartiles and VWAP per period.",
    ),
    ServiceSpec(
        "price_changes",
        "market",
        "/market/price-changes",
        PriceChangesRequest,
        "market.read",
        "Change between periods; optional ranking of products.",
    ),
    ServiceSpec(
        "market_statistics",
        "market",
        "/market/statistics",
        StatisticsRequest,
        "market.read",
        "Descriptive statistics with eligibility.",
    ),
    ServiceSpec(
        "compare_products",
        "market",
        "/market/compare-products",
        CompareProductsRequest,
        "market.read",
        "Several products, indexed when units differ.",
    ),
    ServiceSpec(
        "compare_regions",
        "market",
        "/market/compare-regions",
        CompareRegionsRequest,
        "market.read",
        "Regional medians, spread and coverage (seller warehouse region).",
    ),
    ServiceSpec(
        "compare_sellers",
        "market",
        "/market/compare-sellers",
        CompareSellersRequest,
        "market.read",
        "Seller price levels and premium versus the same-week market median.",
    ),
    ServiceSpec(
        "transaction_volume",
        "market",
        "/market/volume",
        VolumeRequest,
        "market.read",
        "Deals, quantity and value per period.",
    ),
    ServiceSpec(
        "price_distribution",
        "market",
        "/market/distribution",
        DistributionRequest,
        "market.read",
        "Histogram and box statistics.",
    ),
    ServiceSpec(
        "price_dispersion",
        "market",
        "/market/dispersion",
        DispersionRequest,
        "market.read",
        "Cross-seller dispersion (CV, IQR) over time.",
    ),
    ServiceSpec(
        "concentration",
        "market",
        "/market/concentration",
        ConcentrationRequest,
        "market.read",
        "HHI and CR4 of the exchange-traded segment per quarter.",
    ),
    ServiceSpec(
        "compare_periods",
        "market",
        "/market/compare-periods",
        ComparePeriodsRequest,
        "market.read",
        "Two periods side by side with the change and its coverage.",
    ),
    ServiceSpec(
        "detect_anomalies",
        "screening",
        "/analysis/anomalies",
        AnomalyRequest,
        "market.read",
        "Robust outliers in a market or seller series.",
    ),
    ServiceSpec(
        "detect_structural_changes",
        "screening",
        "/analysis/structural-changes",
        StructuralChangeRequest,
        "market.read",
        "Change points (PELT or CUSUM) with segment levels.",
    ),
    ServiceSpec(
        "price_synchronization",
        "screening",
        "/analysis/synchronization",
        SynchronizationRequest,
        "signals.read",
        "Same-period, same-direction moves by groups of independent sellers versus an independent control.",
    ),
    ServiceSpec(
        "residual_correlation",
        "screening",
        "/analysis/residual-correlation",
        ResidualCorrelationRequest,
        "signals.read",
        "Seller-pair co-movement after removing the market move; circular-shift test with FDR.",
    ),
    ServiceSpec(
        "market_benchmarks",
        "screening",
        "/analysis/benchmarks",
        BenchmarkRequest,
        "market.read",
        "Exchange prices against public reference series where the mapping is defensible.",
    ),
    ServiceSpec(
        "repeated_parallel_movements",
        "screening",
        "/analysis/parallel-movements",
        ParallelMovementsRequest,
        "signals.read",
        "Episodes of group-specific moves and their repetition.",
    ),
    ServiceSpec(
        "economic_context",
        "screening",
        "/analysis/economic-context",
        EconomicContextRequest,
        "market.read",
        "Tested drivers: exchange rate, seasonality, common shocks, reference prices.",
    ),
    ServiceSpec(
        "market_shock_indicators",
        "screening",
        "/analysis/shock-indicators",
        ShockIndicatorsRequest,
        "market.read",
        "Breadth of moves across sellers: market-wide versus group-specific.",
    ),
    ServiceSpec(
        "forecast_prices",
        "screening",
        "/analysis/forecast",
        ForecastRequest,
        "market.read",
        "Forecast with intervals and a rolling-origin backtest, only when the history is long enough.",
    ),
    ServiceSpec(
        "data_contamination",
        "screening",
        "/analysis/contamination",
        ContaminationRequest,
        "market.read",
        "Results with and without excluded or low-quality records.",
    ),
    ServiceSpec(
        "analysis_limitations",
        "screening",
        "/analysis/limitations",
        LimitationsRequest,
        "market.read",
        "Missing prerequisites for a topic, stated precisely.",
    ),
    ServiceSpec(
        "detection_methods",
        "screening",
        "/analysis/methods",
        MethodsRequest,
        "market.read",
        "Definitions, thresholds and versions of every method.",
    ),
    ServiceSpec(
        "rolling_indicators",
        "screening",
        "/analysis/rolling-indicators",
        RollingIndicatorsRequest,
        "market.read",
        "Moving average, rolling median and rolling volatility of an observed price series; a window with an"
        " unobserved period gives no value.",
    ),
)

SERVICES_BY_NAME = {s.name: s for s in SERVICES}


def resolve_service(name: str) -> Callable[..., Any] | None:
    """The implementation of a contract service, or None while its owner has not implemented it.

    Used by the analyst tool registry so a tool is registered only when its service exists."""
    import importlib

    spec = SERVICES_BY_NAME.get(name)
    if spec is None:
        return None
    try:
        module = importlib.import_module(f"xray.modules.{spec.owner}.service")
    except ModuleNotFoundError:
        return None
    return getattr(module, name, None)
