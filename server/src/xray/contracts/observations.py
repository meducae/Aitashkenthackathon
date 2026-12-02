"""Read access to the observation layer (`obs.*`) for screens that show observed series as they are: product pages
(wholesale exchange ranges and quotes, retail averages, district prices) and economic factors (CBU USD/UZS, base rate).

Owner: session `data` (module `observations`). Endpoints (/api/v1), permission market.read:
  GET /observations/datasets?product_id=        list[ObservationDatasetOut]: one item per dataset covering the product;
                                                 each (product_key, price_type) of an item is one series request
  GET /observations/series   ObservationSeriesRequest -> AnalyticResult
  GET /observations/factors  FactorSeriesRequest     -> AnalyticResult

One response = one dataset, one product_key, one price type, one frequency, one data class. A screen that shows
wholesale and retail dynamics calls once per series and draws them side by side; nothing is averaged across
datasets, price types or classes. Units come from the source (`price_unit_label`) or are stated as unknown
("birlik ko‘rsatilmagan"); none is assumed. Result tables: period, value (or min/max columns for range series),
observations, entities; lineage via source_refs (observation ids capped)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from xray.contracts.analytics import StrictModel
from xray.core.schemas import ApiModel, Provenance


class ObservationSeriesRequest(StrictModel):
    dataset_id: str
    product_key: str | None = None
    product_id: str | None = None  # registry-level product: one series per product_key is returned as tables
    price_type: str
    entity_id: str | None = None  # None: product level (median across entities, entity count stated)
    freq: Literal["day", "week", "month"] | None = (
        None  # None: the dataset's own frequency; never finer than it
    )
    date_from: date | None = None
    date_to: date | None = None


class FactorSeriesRequest(StrictModel):
    factor_id: str  # usd_uzs | cbu_base_rate | ...
    dataset_id: str | None = (
        None  # default: the observed official source (e.g. cbu_rates); synthetic never default
    )
    date_from: date | None = None
    date_to: date | None = None
    freq: Literal["day", "week", "month"] = "day"
    limit: int = Field(default=2000, ge=1, le=20000)


class ObservationProductKey(ApiModel):
    product_key: str
    label: str
    spec_label: str | None = None


class ObservationPriceType(ApiModel):
    price_type: str
    label_uz: str
    primary: bool


class ObservationDatasetOut(ApiModel):
    dataset_id: str
    label: str
    data_class: Provenance
    market_type: Literal[
        "exchange", "wholesale", "retail"
    ]  # exchange and wholesale belong to the wholesale side
    entity_level: Literal[
        "seller", "product"
    ]  # seller-level series, or product-level (aggregate or quotation) only
    geography: Literal["national", "region", "city", "district"]
    freq: Literal["day", "week", "month"]
    product_keys: list[ObservationProductKey]
    price_types: list[ObservationPriceType]
    price_unit_label: str | None  # None: the source states no unit ("birlik ko‘rsatilmagan")
    coverage_start: date | None
    coverage_end: date | None
    source_url: str | None  # attribution link required by the source's terms
