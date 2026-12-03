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
("birlik ko‘rsatilmagan"); none is assumed. Lineage via source_refs (observation ids capped).

Series table `series` (one per response; the web builds its chart from these roles and types):
  period                date     dimension  the period's first day (the day, the ISO week's Monday, the month's 1st)
  value                 decimal  measure    the price of one price type; unit = the source's unit, or None
  value_min, value_max  decimal  measure    instead of `value` when price_type is "range": the dataset's range_min
                                            and range_max of the same rows, drawn as two lines; never averaged
  observations          integer  measure    observations behind the period's value
  entities              integer  measure    entities behind it; at product level each price column is the median
                                            across these entities
Every period of the requested window at the series frequency is a row; a period without observations has null prices
and observations = 0, so the chart shows a gap. Day series list only the trading days of the dataset's calendar
(meta.datasets.calendar_id), and quality.limitations states the calendar basis. Datasets with range bounds list
"range" as their primary price type in ObservationDatasetOut.price_types."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from xray.contracts.analytics import StrictModel
from xray.core.schemas import ApiModel, Provenance

SERIES_TABLE = "series"
REGIONS_TABLE = "regions"  # GET /observations/regions: one period of one series across regions or districts
RANGE_PAIR = "range"  # price_type for a dataset's range_min/range_max pair: columns value_min and value_max


class ObservationSeriesRequest(StrictModel):
    dataset_id: str
    product_key: str  # from ObservationDatasetOut.product_keys
    price_type: str  # one of the dataset's price types, or "range" for its min/max pair
    entity_id: str | None = None  # None: product level (median across entities, entity count stated)
    freq: Literal["day", "week", "month"] | None = (
        None  # None: the dataset's own frequency; never finer than it
    )
    date_from: date | None = None
    date_to: date | None = None


class ObservationRegionsRequest(StrictModel):
    """One period of one series across the geographic units its price type is published for (region or district),
    e.g. narx.stat.uz average_market for all 14 regions in one week: the command center's regional map."""

    dataset_id: str
    product_key: str
    price_type: str  # a price type whose geography is region or district (the min/max pair is not mapped)
    period: date | None = None  # any day of the period in the dataset's frequency; None: the newest with data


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
    # Uzbek Latin. label_basis says where it comes from: catalogue (our catalogue's name), source (the source's own
    # Latin, apostrophes typeset), transliteration (Cyrillic converted letter by letter; screens mark it). None: a
    # snapshot built before labels had a basis.
    label: str
    # The specification as stored with the observations (kept for existing screens).
    spec_label: str | None = None
    source_label: str | None = None  # the source's own text, verbatim: evidence, shown as "Manbada: «…»"
    label_basis: Literal["catalogue", "source", "transliteration"] | None = None
    price_unit_label: str | None = None  # the key's own unit when the dataset's units differ


class ObservationPriceType(ApiModel):
    price_type: str
    label_uz: str
    primary: bool
    # The geographic level of this price type's series: from the statistics' own level (region_aggregate -> region,
    # city_aggregate -> city, district_aggregate -> district), else the level the source states (an exchange's
    # quotes are national), else region when every row names one. None: not known.
    geography: Literal["national", "region", "city", "district"] | None = None


class ObservationDatasetOut(ApiModel):
    dataset_id: str
    label: str
    data_class: Provenance
    demo: bool = False  # README decision 53: a generated demo dataset (meta.dataset_demo); badge it
    market_type: Literal[
        "exchange", "wholesale", "retail"
    ]  # exchange and wholesale belong to the wholesale side
    entity_level: Literal[
        "seller", "product"
    ]  # seller-level series, or product-level (aggregate or quotation) only
    # The coarsest level among the price types; "national" only where the source states it. None: no level is
    # known (an upload whose rows name no region).
    geography: Literal["national", "region", "city", "district"] | None
    freq: Literal["day", "week", "month"]
    product_keys: list[ObservationProductKey]
    price_types: list[ObservationPriceType]
    price_unit_label: str | None  # None: the source states no unit ("birlik ko‘rsatilmagan")
    coverage_start: date | None
    coverage_end: date | None
    source_url: str | None  # attribution link required by the source's terms
