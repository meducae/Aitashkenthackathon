"""Daily surveillance (directive 04, uzex_daily_surveillance_engine; area 2 "UZEX Surveillance").

Automates the analysts' spreadsheet: enterprise x date price matrix with daily changes, consecutive increases and
episodes highlighted by documented conditions. Reads obs.price_observations; one series = dataset x entity x
product_key x price_type x unit x market/contract type. Price types are never mixed (range_min and range_max are two
series, never averaged).

Endpoints (/api/v1), permission market.read unless stated:
  GET  /surveillance/datasets                       list[SurveillanceDataset]: the filter lists (price types, products,
                                                    entities, coverage), independent of the paged matrix rows
  GET  /surveillance/uzex/matrix                    MatrixRequest -> MatrixResponse (server-side paging and sorting)
  GET  /surveillance/uzex/matrix.xlsx               same filters -> Excel workbook (market.export), dataset label in it
  GET  /surveillance/uzex/enterprises/{entity_id}   ?dataset_id=&product_key=&price_type= -> EnterpriseSeries
  GET  /surveillance/price-episodes                 EpisodeQuery -> Page[Episode]
  GET  /surveillance/signals                        SignalQuery -> Page[SurveillanceSignal]   (signals.read)
  GET  /surveillance/signals/{id}                   SurveillanceSignal with evidence rows      (signals.read)
  GET  /surveillance/rules                          list[MonitoringRule] (versions, params, legal basis)
  POST /surveillance/runs                           SurveillanceRunRequest -> JobRef (screening.run): episodes + signals
  GET  /surveillance/runs?dataset_id=               list[SurveillanceRunOut], newest first, so the UI can say
                                                    "not computed yet" instead of showing an empty list
  POST /surveillance/verify-upload                  multipart form: `file` (price observation CSV v1) and
                                                    `data_class` (form string, a Provenance value) -> UploadVerification:
                                                    the same engine on the uploaded rows only, with line-level lineage
                                                    so a reviewer can recompute a card. In this response observation ids
                                                    are `line:<n>` (1-based data line, header excluded).

Formulas (fixed): r_t = 100 * (P_t / P_prev - 1) between consecutive observed trading days of one series;
episode R = 100 * (P_end / P_before - 1) (never a sum of daily percentages). A missing observation on a trading day
is `missing`, never `unchanged`; non-trading days are not stable-price days; no forward filling."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from xray.contracts.analytics import StrictModel
from xray.contracts.investigations import CaseCreate
from xray.core.schemas import ApiModel, DataContext, DecimalStr, Provenance

EpisodeMode = Literal["strict", "non_decreasing", "flat_interrupted"]
CellStatus = Literal["observed", "missing", "non_trading"]
# all: every daily series of the dataset; social_basket: registry B, VMQ-716 annex 1 (surveillance/scope.py)
SurveillanceScope = Literal["all", "social_basket"]
# Cell flags; each has a documented condition in MatrixResponse.legend. Red is used only for flagged conditions.
CellFlag = Literal[
    "increase",
    "decrease",
    "unchanged",
    "consecutive_increase",
    "episode_start",
    "episode",
    "sudden_increase",
    "sharp_price_swing",
    "below_min_move",
    "scale_break",  # price_data_guard: a 10x jump or fall between consecutive observations, a data issue
    "data_conflict",  # price_data_guard: several prices for one series on one day; the day has no price
]


# The frequency of a series' stored observations (obs.price_observations.freq): every chart states its source,
# frequency, unit and period (directive 11 §20).
SeriesFrequency = Literal["day", "week", "month"]


class MatrixRequest(StrictModel):
    dataset_id: str
    registry_id: Literal["exchange_listed", "essential_goods"] | None = None
    product_key: list[str] = Field(default_factory=list, max_length=20)
    entity_id: list[str] = Field(default_factory=list, max_length=200)
    price_type: str | None = None  # default: the dataset's primary daily price type
    date_from: date | None = None
    date_to: date | None = None
    mode: EpisodeMode = "strict"
    # None: the active price_episode rule's floor (0.01 in v1, above uzex.uz's 1-so‘m rounding jitter); 0 reproduces
    # the raw spreadsheet.
    min_move_pct: float | None = Field(default=None, ge=0.0, le=50.0)
    sort: Literal["cumulative_desc", "consecutive_desc", "last_change_desc", "entity"] = "consecutive_desc"
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class MatrixCell(ApiModel):
    date: date
    status: CellStatus
    price: DecimalStr | None = None
    change_pct: float | None = None  # vs the previous observed trading day of the series
    change_abs: DecimalStr | None = None
    flags: list[CellFlag] = Field(default_factory=list)
    observation_ids: list[str] = Field(default_factory=list)


class EpisodeSummary(ApiModel):
    episode_key: str
    start_date: date
    end_date: date
    before_price: DecimalStr
    end_price: DecimalStr
    cumulative_pct: float
    increases: int
    status: Literal["ongoing", "closed"]


class MatrixRow(ApiModel):
    series_key: str
    entity_id: str
    entity_label: str  # display label; synthetic sellers are codes, never names
    owner_id: str | None
    owner_verified: bool
    product_key: str
    spec_label: str
    price_type: str
    price_unit_label: str
    frequency: SeriesFrequency = (
        "day"  # directive 11 §20: the stored observations' frequency; every chart states it
    )
    # Region is part of the series key: one seller's regional rows are separate rows, never a median across regions.
    region_id: str | None
    region_label: str | None
    cells: list[MatrixCell]
    last_price: DecimalStr | None
    last_change_pct: float | None
    consecutive_increases: int
    period_change_pct: float | None  # first to last observed price in the window, ratio-based
    current_episode: EpisodeSummary | None
    episodes_in_window: int
    # Staleness of the whole series at the snapshot build date (surveillance/freshness.py): the newest observation is
    # older than 2 x the source's expected cadence + 7 days. Sources without a cadence are never stale.
    last_observation_date: date | None = None
    stale: bool = False


class LegendItem(ApiModel):
    flag: CellFlag
    tone: Literal[
        "neutral", "flag"
    ]  # "flag" = a documented monitoring condition: drawn red, always with text
    meaning_uz: str
    condition: str  # the exact rule, with thresholds and their version
    legal_basis: str | None = None


class MonitoringRule(ApiModel):
    rule_id: str
    version: str
    params: dict[str, float | int | str | bool | None]
    description_uz: str
    legal_basis: str | None
    active: bool


class MatrixResponse(ApiModel):
    context: DataContext
    mode: EpisodeMode  # the episode mode applied
    min_move_pct: float  # the movement floor applied (request value, or the rule's default)
    dates: list[date]
    calendar: dict[str, bool]  # ISO date -> is_trading_day (basis in limitations)
    rows: list[MatrixRow]
    total_rows: int
    limit: int
    offset: int
    rules: list[MonitoringRule]
    legend: list[LegendItem]
    limitations: list[str]


class EpisodeQuery(StrictModel):
    dataset_id: str
    product_key: list[str] = Field(default_factory=list, max_length=20)
    entity_id: list[str] = Field(default_factory=list, max_length=200)
    status: Literal["ongoing", "closed"] | None = None
    min_cumulative_pct: float | None = None
    scope: SurveillanceScope = "all"
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class SignalQuery(StrictModel):
    dataset_id: str
    kind: list[str] = Field(default_factory=list, max_length=20)
    product_key: list[str] = Field(default_factory=list, max_length=20)
    entity_id: list[str] = Field(default_factory=list, max_length=200)
    tier: Literal["high", "medium", "low", "info"] | None = None
    scope: SurveillanceScope = "all"
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class SourcePage(ApiModel):
    """The source's own page for one contract over given days (uzex.uz /home/monitoring?contractid=…&start=…&end=…,
    end exclusive), from the observation's stored page URL (surveillance/sources.py). Absent where no page URL with a
    contract id is stored."""

    contract_id: str
    url: str


class Episode(ApiModel):
    id: str
    episode_key: str
    dataset_id: str
    data_class: str
    series_key: str
    entity_id: str
    entity_label: str
    product_key: str
    price_type: str
    mode: EpisodeMode
    before_date: date
    start_date: date
    end_date: date
    before_price: DecimalStr
    end_price: DecimalStr
    cumulative_pct: float
    increases: int
    observed_days: int
    calendar_days: int
    missing_trading_days: int
    status: Literal["ongoing", "closed"]
    rule_version: str
    observation_ids: list[str]
    last_observation_date: date | None = None  # of the episode's series, as in MatrixRow
    stale: bool = False
    # Stored ids of the run's signals on the same series whose period lies inside [start_date, end_date] (a
    # persistent increase is the episode itself; a sudden increase is one of its steps). Empty when the episode was
    # not stored (an uploaded file) or was stored before this field existed.
    signal_ids: list[str] = Field(default_factory=list)
    # The source pages of the episode's own rows, from before_date to end_date (directive 12 §3).
    source_pages: list[SourcePage] = Field(default_factory=list)


class SurveillanceSignal(ApiModel):
    id: str
    signal_key: str
    kind: str  # sudden_price_increase | persistent_price_increase | sharp_price_swing | ...
    data_class: str
    title: str
    entity_id: str | None = None
    entity_label: str | None
    series_key: str | None = None
    price_type: str | None = None
    product_key: str | None
    start_date: date
    end_date: date
    observed: dict[str, float | str | None]  # observed values with units in the keys' documentation
    threshold: dict[str, float | str | None]
    baseline: dict[str, float | str | None]
    method: str
    rule_version: str
    data_quality: dict[str, float | str | int | None]
    alternatives: list[dict[str, str]]
    recommendation_uz: str
    evidence_observation_ids: list[str]
    priority_tier: Literal["high", "medium", "low", "info"]


class EnterpriseSeries(ApiModel):
    context: DataContext
    series_key: str
    entity_id: str
    entity_label: str
    owner_id: str | None
    owner_verified: bool
    product_key: str
    spec_label: str
    price_type: str
    price_unit_label: str  # e.g. "so‘m/t"; the same values as MatrixRow
    frequency: SeriesFrequency = "day"  # directive 11 §20: the stored observations' frequency
    points: list[MatrixCell]
    episodes: list[Episode]
    signals: list[SurveillanceSignal]


class SurveillanceRunRequest(StrictModel):
    # None: every daily dataset in the current snapshot, one stored run per dataset with its rule versions.
    dataset_id: str | None = None


class SurveillanceRunOut(ApiModel):
    id: str
    dataset_id: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    snapshot_id: str
    rule_versions: dict[str, str]  # rule_id -> version used
    counts: dict[str, int]  # series, episodes, signals by kind
    started_at: str | None
    finished_at: str | None


class PriceTypeOut(ApiModel):
    price_type: str
    label_uz: str
    primary: bool  # the matrix default for this dataset


class DatasetProductOut(ApiModel):
    product_key: str
    label: str
    registry_ids: list[Literal["exchange_listed", "essential_goods"]]


class DatasetEntityOut(ApiModel):
    entity_id: str
    entity_label: str  # synthetic and simulated entities are codes, never names


class SurveillanceDataset(ApiModel):
    dataset_id: str
    label: str
    data_class: Provenance
    price_types: list[PriceTypeOut]
    products: list[DatasetProductOut]
    entities: list[DatasetEntityOut]
    coverage_start: date | None
    coverage_end: date | None
    series_count: int
    source_url: str | None  # attribution link required by the source's terms, e.g. https://www.uzex.uz


class RejectedRow(ApiModel):
    line: int  # 1-based data line, header excluded
    reason: str  # Uzbek, shown to the user
    column: str | None = None


class UploadVerification(ApiModel):
    data_class: Provenance  # as declared by the uploader
    data_class_label: str  # the class label, saying that the uploader declared it
    file_sha256: str
    rows_read: int
    rows_accepted: int
    rejected: list[RejectedRow]  # capped; rejected_total counts all
    rejected_total: int
    conflicts_total: int = (
        0  # rejected rows that share a key with a different price ("Zid narx"), every such row
    )
    series: int
    episodes: list[Episode]  # capped; episodes_total counts all
    episodes_total: int
    signals: list[SurveillanceSignal]  # capped; signals_total counts all
    signals_total: int
    rules: list[MonitoringRule]
    limitations: list[str]  # calendar basis, what a range bound is, leads are not violations, class notes


class SignalClassCounts(ApiModel):
    """One data class's surveillance signals in the current snapshot: the latest succeeded run of each daily dataset of
    that class. Counts by priority tier and by analyst state; never summed with another class (directive 04)."""

    data_class: Provenance
    data_class_label: str
    dataset_ids: list[str]
    computed_at: datetime | None  # the newest of those runs' finish times
    high: int
    medium: int
    low: int
    info: int
    untriaged: int  # no analyst decision yet (state new, or no state)
    reviewing: int  # being reviewed, alone or under an investigation case
    escalated: int
    dismissed: int
    total: int


class SurveillanceOverview(ApiModel):
    """GET /surveillance/overview: the command center's signal counts (directive 08)."""

    snapshot_id: str
    classes: list[SignalClassCounts]  # one entry per data class with a daily dataset; ordered observed first
    datasets_without_run: list[str]  # daily datasets of the snapshot with no succeeded surveillance run yet


class EpisodeContextQuery(StrictModel):
    """GET /surveillance/episode-context: one episode of one seller's series, as the matrix or a stored Episode names
    it (dataset_id, entity_id, product_key, price_type and episode_key are fields of both)."""

    dataset_id: str = Field(min_length=1, max_length=200)
    entity_id: str = Field(min_length=1, max_length=200)
    episode_key: str = Field(min_length=1, max_length=300)
    product_key: str | None = Field(default=None, max_length=200)
    price_type: str | None = Field(default=None, max_length=40)
    series_key: str | None = Field(default=None, max_length=500)  # needed when the seller has several series


class EpisodeBenchmark(ApiModel):
    """The comparison the engine made for this episode (detectors.Benchmark.change): the median change of comparable
    series of the same dataset from before_date to end_date, the subject and its verified owner's series excluded."""

    members: int  # comparable series with a price at both dates
    required: int  # the rule's minimum (abnormal_market_deviation.min_benchmark_series)
    median_pct: float | None  # None: fewer than `required` comparable series
    subject_pct: float  # the episode's own change over the same dates
    deviation_pp: float | None  # subject_pct - median_pct
    series_keys: list[str]
    method_uz: str


class ObservationSource(ApiModel):
    """Where an observation of the episode comes from: the stored source file and its line (meta.source_files)."""

    observation_id: str
    file_name: str | None
    file_sha256: str | None
    line: int | None


class CaseRef(ApiModel):
    id: str
    number: str
    status: str
    title: str


class EpisodeContext(ApiModel):
    """An episode's investigation context resolved in one call (directive 09 §7): the seller, product, dates, the
    benchmark the engine used, every matrix cell of the period with its observations and their source lines, the
    episode's signals, the open case that already holds one of them (only if the user may see it), and a case draft
    that POST /cases accepts as it is."""

    context: DataContext
    episode: Episode
    entity_label: str  # synthetic sellers are codes, never names
    owner_id: str | None
    owner_verified: bool
    spec_label: str
    price_unit_label: str
    frequency: SeriesFrequency = (
        "day"  # directive 11 §20: the stored observations' frequency; every chart states it
    )
    region_id: str | None
    benchmark: EpisodeBenchmark  # members 0: the dataset has no comparable series for this one
    cells: list[MatrixCell]  # before_date to end_date as the matrix shows them; missing days stay missing
    sources: list[ObservationSource]
    signals: list[SurveillanceSignal]  # on this series inside the episode's period, ranked
    open_case: CaseRef | None
    case_draft: CaseCreate
    limitations: list[str]


# ------------------------------------------------------------------------------------------- Market Replay (decision 46)

REPLAY_MAX_TRADING_DAYS = 120
REPLAY_MAX_SERIES = 200


class ReplayQuery(StrictModel):
    """GET /surveillance/replay. Without dates: the last 60 trading days up to the newest observation of the product."""

    dataset_id: str
    product_key: str
    price_type: str
    date_from: date | None = None
    date_to: date | None = None
    series_key: list[str] = Field(default_factory=list, max_length=REPLAY_MAX_SERIES)  # empty: every series


class ReplaySeries(ApiModel):
    series_key: str
    entity_id: str
    entity_label: str  # synthetic sellers are codes, never names
    spec_label: str
    region_id: str | None
    price_unit_label: str
    frequency: SeriesFrequency = (
        "day"  # directive 11 §20: the stored observations' frequency; every chart states it
    )


class ReplayValue(ApiModel):
    series_key: str
    price: DecimalStr  # the stored observation of that day; a series without one that day is absent
    observation_ids: list[str]


class ReplayEpisode(ApiModel):
    """An upward episode as known on the frame's day: recomputed on the points up to that day."""

    episode_key: str  # the same key as the stored episode it grows into
    series_key: str
    start_date: date
    before_price: DecimalStr
    last_price: DecimalStr
    increases: int
    cumulative_pct: float
    status: Literal["ongoing", "closed"]  # closed: a change that day ended it


class ReplaySignal(ApiModel):
    """A signal whose condition held on that day's data (sudden and persistent rise only)."""

    signal_key: str  # the stored signal's key when the run found the same signal
    kind: str
    title: str
    series_key: str
    priority_tier: Literal["high", "medium", "low", "info"]


class ReplayFrame(ApiModel):
    date: date
    trading_day: bool  # false: no session that day by the dataset's calendar
    values: list[ReplayValue]
    episodes: list[ReplayEpisode]
    signals: list[ReplaySignal]


class ReplayOut(ApiModel):
    """Market Replay of stored price observations (never an order book): one frame per calendar day, each holding
    only what the data showed by that day. Missing days stay missing; nothing is filled in."""

    context: DataContext
    data_class: Provenance
    product_key: str
    price_type: str
    date_from: date
    date_to: date
    series: list[ReplaySeries]  # at most REPLAY_MAX_SERIES, most observed in the window first
    series_total: int  # series with an observation in the window, before the cap
    frames: list[ReplayFrame]
    limitations: list[str]


class SummaryQuery(StrictModel):
    dataset_id: str
    scope: SurveillanceScope = "all"
    product_id: str | None = Field(
        default=None, min_length=1, max_length=200
    )  # a family: the key or «<id>~…»
    product_key: list[str] = Field(default_factory=list, max_length=20)


class SummaryCount(ApiModel):
    key: Literal["events_open", "signals_open", "events_ongoing", "episodes_ongoing", "data_limits"]
    label: str
    unit: Literal["event", "row"]  # event: events.build(); row: a stored signal or episode
    value: int


class SurveillanceSummary(ApiModel):
    """GET /surveillance/summary: the counts of one dataset's latest run in one scope, each with its unit."""

    dataset_id: str
    data_class: str
    snapshot_id: str
    run_id: str | None  # None: no succeeded run on this snapshot; every count is 0
    as_of: date | None  # the latest observed day in scope
    scope: SurveillanceScope
    scope_label: str
    scope_basis: str
    product_id: str | None = None
    product_key: list[str] = Field(default_factory=list)
    products: int  # products in scope that have daily series
    series: int  # daily series in scope (one per seller, product, price type, unit, market, contract type, region)
    counts: list[SummaryCount]


class EventQuery(SummaryQuery):
    status: Literal["open", "ongoing"] | None = None  # open: an open rule signal; ongoing: an ongoing member
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class EventMember(ApiModel):
    episode_id: str
    episode_key: str
    series_key: str
    price_type: str
    price_type_label: str
    before_date: date
    start_date: date
    end_date: date
    before_price: DecimalStr
    end_price: DecimalStr
    cumulative_pct: float
    increases: int
    status: Literal["ongoing", "closed"]


class EventSignal(ApiModel):
    signal_id: str
    signal_key: str
    kind: str
    kind_label: str
    rule_id: str
    rule_version: str
    price_type: str | None
    title: str
    priority_tier: str
    state: str  # new | reviewing | escalated | dismissed
    start_date: date
    end_date: date


class SurveillanceEvent(ApiModel):
    """One contract's move over one window: its min and max episodes and every signal on them (events.py)."""

    event_key: str
    dataset_id: str
    data_class: str
    entity_id: str
    entity_label: str
    product_key: str
    product_label: str
    unit_label: str | None
    contract_ids: list[str]
    start_date: date
    end_date: date
    status: Literal["ongoing", "closed"]
    open: bool  # at least one open rule signal
    priority_tier: Literal["high", "medium", "low", "info", "none"]
    members: list[EventMember]
    signals: list[EventSignal]
    source_pages: list[SourcePage]


class MoversQuery(StrictModel):
    dataset_id: str
    scope: SurveillanceScope = "all"
    product_id: str | None = Field(default=None, min_length=1, max_length=200)
    limit: int = Field(default=5, ge=1, le=20)


class MoversWindow(ApiModel):
    from_date: date | None
    to_date: date | None
    basis: str


class MoverRow(ApiModel):
    series_key: str
    entity_id: str
    entity_label: str
    product_key: str
    product_label: str
    price_type: str
    price_type_label: str
    unit_label: str
    contract_ids: list[str]
    from_date: date
    to_date: date
    from_price: DecimalStr
    to_price: DecimalStr
    pct: float


class SurveillanceMovers(ApiModel):
    """GET /surveillance/movers: rises and falls on one comparable window (movers.py)."""

    dataset_id: str
    data_class: str
    as_of: date | None
    scope: SurveillanceScope
    scope_label: str
    scope_basis: str
    window: MoversWindow
    ranked: int  # series observed on both days and compared
    left_out: int  # series observed on only one of the two days
    guarded: int  # changes the price data guard marks as a scale break
    rises: list[MoverRow]
    falls: list[MoverRow]
