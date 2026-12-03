"""Read access to the observation layer (`obs.*`) for screens that show observed series as they are: product pages
(wholesale exchange ranges and quotes, retail averages, district prices) and economic factors (CBU USD/UZS, base rate).

Owner: session `data` (module `observations`). Endpoints (/api/v1), permission market.read:
  GET /observations/datasets?product_id=        list[ObservationDatasetOut]: one item per dataset covering the product;
                                                 each (product_key, price_type) of an item is one series request
  GET /observations/series   ObservationSeriesRequest -> AnalyticResult
  GET /observations/factors  FactorSeriesRequest     -> AnalyticResult
  GET /observations/market-watch  MarketWatchRequest -> MarketWatchOut  (directive 11 §8-9, decision 66; below)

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

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from xray.contracts.analytics import StrictModel
from xray.contracts.results import MethodInfo
from xray.contracts.sources import FreshnessStatus
from xray.core.schemas import ApiModel, DataContext, DecimalStr, Provenance

SERIES_TABLE = "series"
REGIONS_TABLE = "regions"  # GET /observations/regions: one period of one series across regions or districts
REGIONS_PERIODS_TABLE = (
    "periods"  # GET /observations/regions: every period with eligible data, and its source day
)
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


# ------------------------------------------------------------------------------------------------------ market watch
# GET /observations/market-watch (directive 11 §8-9, README decision 66): the one market read model behind the ticker,
# the overview table and the product heatmap. One call per view; the client computes no change and no scale.
#
# Rows. One row per series at product level: (dataset, product_key, price type, geography unit). Its value in a period is
# the series value of GET /observations/series (each entity's median in the period, then the median across entities;
# a range pair's envelope), so a row and its chart always agree. Rows never mix datasets, units, price types or
# classes, and a row's `group` keeps observed, synthetic and demo rows apart: never ranked or coloured on one scale.
#
# Changes ("previous", "1W", "1M"), computed only between comparable observations and with the interval stated:
#   previous  the latest recorded period against the series' previous recorded period (basis: trading_day on a
#             trading calendar, calendar_day without one, week, month)
#   1W, 1M    the latest recorded period against the newest recorded period at or before latest - 7 days (1W) or
#             latest - 1 calendar month (1M), and not more than 7 (1W) or 14 (1M) days before that target; otherwise
#             comparable=False with the reason. Offered only where the series' frequency allows: day 1W and 1M, week
#             1M, month neither ("previous" is that series' own week or month).
#   Both values of a change come from the same matched panel: the entities with a value in both periods; `entities`
#   states it, and a change without a common entity is not comparable. A range pair's change is the requested bound's
#   (`bound`); the band itself is never turned into one price.
#
# Sparkline: the series' recorded periods only, newest last, at most `sparkline_points`; nothing is interpolated.
# Providers (decision 66) fill their own fields and say so in `providers`: surveillance episodes and signals, intl
# benchmark deviation, fiscal retail and receipt rows. A provider that is absent or failed leaves its fields None.
MARKET_WATCH_METHOD = "observations.market_watch"
MarketWatchInterval = Literal["previous", "1W", "1M"]
MarketWatchGroupId = Literal["observed", "synthetic", "demo"]
Geography = Literal["national", "region", "city", "district"]


class MarketWatchRequest(StrictModel):
    product_id: str | None = None  # terminal key product_id: one registry product; None: every product
    product_key: str | None = None  # terminal key product_key: one comparable specification
    dataset_id: str | None = None  # terminal key dataset_id
    market: Literal["exchange", "retail"] | None = (
        None  # terminal key market; exchange includes wholesale rows
    )
    registry: Literal["exchange_listed", "essential_goods"] | None = (
        None  # products of one regulatory registry
    )
    # Terminal keys region and district (SOATO). National rows always stay (geography "national"); a region-level
    # series gives that region's own value; a district-level series appears only with `district`. No value is derived
    # from another level.
    region: str | None = None
    district: str | None = None
    origin: Literal["observed", "synthetic"] = "observed"  # terminal key origin: one origin per analysis
    include_demo: bool = True  # decision 53: labelled demo rows for products without observed rows
    range_bound: Literal["min", "max"] = "min"  # which bound a range pair's changes are computed on
    sparkline_points: int = Field(default=30, ge=2, le=120)


class MarketWatchValue(ApiModel):
    period: date  # the period's first day (the day, the ISO week's Monday, the month's 1st)
    value: DecimalStr | None = None  # single price types
    value_min: DecimalStr | None = None  # range pairs: the published band, never averaged
    value_max: DecimalStr | None = None
    observations: int
    entities: int
    ref: str  # identity of the observations behind the value: a ticker transitions only when it changes
    observation_ids: list[str]  # lineage (/sources/lineage), capped at MAX_OBSERVATION_IDS


class MarketWatchPoint(ApiModel):
    period: date
    value: DecimalStr | None = None
    value_min: DecimalStr | None = None
    value_max: DecimalStr | None = None


class MarketWatchChange(ApiModel):
    interval: MarketWatchInterval
    basis: Literal["trading_day", "calendar_day", "week", "month"]
    to_period: date
    from_period: date | None  # None: no recorded period qualifies
    comparable: bool
    from_value: DecimalStr | None = None  # the matched panel's value in from_period
    to_value: DecimalStr | None = None  # and in to_period (equals latest only when the panel is every entity)
    abs_change: DecimalStr | None = None  # in the row's unit
    pct_change: float | None = None  # percent: 12.5 means +12.5 %
    entities: int = 0  # the matched panel
    reason: str | None = None  # Uzbek, one line, when comparable is False
    # Periods of the row's frequency strictly between from_period and to_period without a recorded value (trading
    # days on a calendar): a change across missing periods says so (directive 11 §20, missing observations).
    missing_periods: int | None = None


class MarketWatchDispersion(ApiModel):
    """Spread across the geography units of the series' own level in the latest period (region and district series);
    the units' own published values, never derived from another level."""

    level: Literal["region", "city", "district"]
    period: date
    units: int
    cv: float | None  # coefficient of variation (standard deviation / mean), None below 3 units
    min_value: DecimalStr | None
    max_value: DecimalStr | None


class MarketWatchCoverage(ApiModel):
    first_period: date
    last_period: date
    periods_with_data: int  # recorded periods in the sparkline window
    periods_in_window: int  # periods of the series' frequency (trading days on a calendar) in that window
    stale: bool  # the series ends long before the snapshot (observations.series' staleness rule)
    note: str | None = None


class MarketWatchSource(ApiModel):
    source_id: str
    label: str
    url: str | None  # attribution link required by the source's terms
    attribution: str | None
    freshness: FreshnessStatus
    last_received_at: datetime | None


class MarketWatchQuality(ApiModel):
    excluded: int  # the series' observations held out (quarantined or rejected) in the sparkline window
    open_reviews: int  # record-decision queue items of the series still awaiting a decision
    flags: list[str]  # Uzbek, one line each: unit not stated, lot price, stale series, calendar basis ...


class MarketWatchCount(ApiModel):
    count: int
    event_keys: list[str]  # terminal key `event` values ("episode:<id>", "signal:<key>"), at most 10
    as_of: date | None = None


class MarketWatchBenchmark(ApiModel):
    benchmark_id: str
    label: str
    deviation_pct: float | None  # the row's value against the benchmark, percent; None when not comparable
    period: date | None
    data_class: Provenance
    note: str | None = None


class MarketWatchRow(ApiModel):
    row_id: str  # stable across snapshots: dataset_id|product_key|price_type|geography unit
    group: MarketWatchGroupId
    provider_id: str  # "observations", or the provider that added the row ("fiscal.retail")
    product_id: str
    product_label: str  # Uzbek Latin catalogue name
    category: str | None
    registry_entry_ids: list[str]  # regulatory registry entries the product is mapped to (confirmed mappings)
    product_key: str
    spec_label: str | None  # Uzbek Latin label of the specification
    source_label: str | None  # the source's own text, verbatim
    label_basis: Literal["catalogue", "source", "transliteration"] | None
    dataset_id: str
    dataset_label: str
    data_class: Provenance
    demo: bool  # decision 53: a generated demo dataset; badge "Namuna ma’lumot"
    # A row of the curated primary dataset for its market (MarketWatchOut.default_dataset_id); never an upload.
    primary: bool = False
    market_type: Literal["exchange", "wholesale", "retail"]
    price_type: str  # RANGE_PAIR for a min/max pair
    price_type_label: str
    bound: Literal["value", "min", "max"]  # what the changes are computed on
    freq: Literal["day", "week", "month"]
    geography: Geography | None
    region: str | None  # the unit of a region- or district-level row (SOATO)
    district: str | None
    # The place the row's prices describe, in Uzbek: «Respublika» for national rows, the region's name for a region view
    # or a single-region series (SIAT: «Toshkent shahri»), «Barcha hududlar» for a series pooled over regions. None:
    # a district row (the screen names the district). A city price is never shown as the national one.
    place: str | None = None
    unit: str | None  # normalised unit code (t, kg, l, pcs); None: the source states none
    price_unit_label: str | None  # "so‘m/t"; None: "birlik ko‘rsatilmagan" (never a unit for a lot price)
    currency: Literal["UZS"] = "UZS"
    latest: MarketWatchValue
    changes: list[MarketWatchChange]
    sparkline: list[MarketWatchPoint]
    dispersion: MarketWatchDispersion | None = None
    coverage: MarketWatchCoverage
    source: MarketWatchSource
    quality: MarketWatchQuality
    episodes: MarketWatchCount | None = None  # provider surveillance.episodes: active increase episodes
    signals: MarketWatchCount | None = None  # provider surveillance.signals: open investigation signals
    benchmark: MarketWatchBenchmark | None = None  # provider intl.benchmark


class MarketWatchScale(ApiModel):
    """The colour scale of one group: computed over that group's comparable rows only."""

    metric: Literal["pct_change_previous"] = "pct_change_previous"
    min: float | None
    max: float | None


class MarketWatchGroup(ApiModel):
    group: MarketWatchGroupId
    label: str  # Uzbek: "Kuzatilgan narxlar", "Sintetik baholash — tashkilotchi namunasi", "Namuna ma’lumot"
    data_classes: list[Provenance]
    demo: bool
    rows: list[MarketWatchRow]
    scale: MarketWatchScale


class MarketWatchGap(ApiModel):
    """A product in scope with no row: shown as honestly unavailable, never filled."""

    product_id: str
    product_label: str
    registry_entry_ids: list[str]
    reason: str  # Uzbek, one line


class MarketWatchProvider(ApiModel):
    provider_id: (
        str  # "surveillance.episodes" | "surveillance.signals" | "intl.benchmark" | "fiscal.retail" ...
    )
    owner: str  # the session owning the provider's module
    status: Literal["ok", "unavailable", "failed"]
    rows_added: int = 0
    cells_filled: int = 0
    note: str | None = None


class MarketWatchOut(ApiModel):
    snapshot_id: str
    built_at: datetime | None
    request: MarketWatchRequest
    groups: list[MarketWatchGroup]  # observed (or synthetic) first, demo last; empty groups omitted
    unavailable: list[MarketWatchGap]
    contexts: list[DataContext]  # one per dataset in the rows: source, class, coverage and notes
    providers: list[MarketWatchProvider]
    # Uzbek one-liners for the whole view, including a request key the view cannot honour (terminal rule: say so,
    # never substitute a value).
    notes: list[str] = Field(default_factory=list)
    method: MethodInfo
    computed_at: datetime
    # The terminal's default dataset for this request (curated per market and origin: uzex.uz monitoring for the
    # exchange, narx.stat.uz for retail, the organizer's sample for synthetic), when it has rows here; the requested
    # dataset_id when one is given. Uploaded files are never a default: they appear only when selected by dataset_id.
    default_dataset_id: str | None = None
