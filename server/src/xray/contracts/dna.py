"""Market DNA and price explanation (directive 04, market_dna_engine, price_explanation_engine) and district-level
local markets (local_market_intelligence, district level only: no store coordinates exist).

Endpoints (/api/v1), permission market.read unless stated:
  GET  /market-dna/profiles?entity_id=&product_key=&dataset_id=   Page[DnaProfileOut]
  GET  /market-dna/profiles/{id}                                   DnaProfileOut with parameters
  GET  /market-dna/{entity_id}                                     latest profiles of an entity
  POST /market-dna/estimate                    DnaEstimateRequest -> JobRef (screening.run)
  POST /price-explanations                     ExplanationRequest -> ExplanationOut (or JobRef when long)
  GET  /price-explanations/{id}                ExplanationOut
  GET  /geographic-markets                     MarketsQuery -> AnalyticResult: district markets with observed coverage
  GET  /geographic-markets/{id}/competitors    CompetitorsQuery -> AnalyticResult: district comparison (observed
                                               sellers only; no market shares)
  GET  /geographic-markets/observations        DistrictObservationsQuery -> AnalyticResult: one row per district
                                               and period with the previous observed period, the exact change and
                                               the source row (directive 06 evidence path)
  GET  /market-dna/decision-history           DecisionHistoryQuery -> DecisionHistoryOut: one seller's price
                                               decisions on one product and price type (directive 06 frame 4)

Rules: every parameter carries full provenance and a status; partial profiles are allowed and fictional values are
never filled in; aggregate profiles are never shown as an enterprise's; daily rigidity is never estimated from
monthly data; pass-through models are validated out of sample; decompositions are in log space without double
counting correlated drivers; every alternative explanation gets one evidence state."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from xray.contracts.analytics import StrictModel
from xray.core.schemas import ApiModel, DataContext

ParameterStatus = Literal["observed", "estimated", "assumed_for_simulation", "not_identifiable"]
EvidenceState = Literal[
    "supported_by_available_data",
    "consistent_with_available_data",
    "insufficient_evidence",
    "contradicted_by_available_data",
    "not_evaluated",
]
EVIDENCE_STATE_LABELS_UZ: dict[str, str] = {
    "supported_by_available_data": "Mavjud ma’lumot tasdiqlaydi",
    "consistent_with_available_data": "Mavjud ma’lumotga zid emas",
    "insufficient_evidence": "Dalil yetarli emas",
    "contradicted_by_available_data": "Mavjud ma’lumot rad etadi",
    "not_evaluated": "Baholanmagan",
}


class Uncertainty(ApiModel):
    se: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    level: float | None = None  # e.g. 0.95
    method: str | None = None


class DnaParameterOut(ApiModel):
    parameter_id: str
    component: Literal[
        "price_behavior", "sensitivity", "pass_through", "rigidity", "competition", "chain", "local"
    ]
    label_uz: str
    value: float | None
    unit: str | None
    method: str
    source_dataset: str
    period_start: date | None
    period_end: date | None
    n_obs: int
    coverage: float | None
    uncertainty: Uncertainty | None
    validation: dict[str, float | str | None] | None
    model_version: str
    status: ParameterStatus
    note_uz: str | None = None
    # Directive 14 §11: the method's required sample for this parameter and what it counts (null: counts and coverage,
    # which need none). Stated with every parameter, whether or not it was identifiable.
    min_n: int | None = None
    min_n_basis: str | None = None


class DnaProfileOut(ApiModel):
    id: str
    context: DataContext
    entity_type: str
    entity_id: str
    entity_label: str
    owner_id: str | None
    product_key: str
    price_type: str  # one profile describes one price series
    market_type: str
    geography: dict[str, str | None]  # region_id, district
    profile_type: Literal["wholesale", "retail", "aggregate"]
    observation_freq: Literal["day", "week", "month"]
    window_start: date
    window_end: date
    parameters: list[DnaParameterOut]
    missing_components: list[str]  # components that could not be estimated, with reasons in the parameters


class DnaEstimateRequest(StrictModel):
    dataset_id: str
    entity_id: list[str] = Field(default_factory=list, max_length=200)
    product_key: list[str] = Field(default_factory=list, max_length=30)
    window_start: date | None = None
    window_end: date | None = None


Driver = Literal[
    "usd_uzs",
    "wholesale_price",
    "seasonality",
    "common_market_shock",
    "retail_benchmark",
    "inflation",
    "fuel",
]
DEFAULT_DRIVERS: list[Driver] = ["usd_uzs", "wholesale_price", "seasonality", "common_market_shock"]


class ExplanationRequest(StrictModel):
    dataset_id: str
    product_key: str
    entity_id: str | None = None  # None: the market (aggregate) series
    price_type: str | None = None
    event_start: date
    event_end: date
    signal_id: str | None = None
    episode_id: str | None = None
    drivers: list[Driver] = Field(default_factory=lambda: list(DEFAULT_DRIVERS))


class FactorOut(ApiModel):
    factor: str
    factor_class: Literal["external", "internal", "competition"]
    evidence_state: EvidenceState
    contribution_log: float | None
    contribution_pct: float | None
    interval: Uncertainty | None
    details: dict[str, float | str | int | None]


ComparedModel = Literal[
    "drivers", "drivers_robust", "drift", "zero_change", "seasonal_naive", "control_median"
]


class ModelScore(ApiModel):
    """One forecasting model scored out of sample on the driver model's own rolling origins (directive 09 §10): fitted
    on the training rows before each origin, it predicts that row's change. Paired with the driver model on the same
    origins, so a shared outlier cancels."""

    model: ComparedModel
    label_uz: str
    oos_rmse: float | None  # log points
    n: int  # origins
    mse_diff: (
        float | None
    )  # this model's mean squared error minus the driver model's (< 0: it forecasts better)
    mse_diff_se: float | None  # standard error of that paired mean difference
    note_uz: str | None = None


class PathContribution(ApiModel):
    factor: str
    log: float  # cumulative from the base period
    se: float | None  # None where the term carries no standard error


class ExplanationPathStep(ApiModel):
    """One grid period from the base to the end period, every value cumulative from the base (price ≈
    P_base · exp(value)). A missing period keeps observed_log null, never filled; expected values are null when the
    decomposition is not valid."""

    period: date
    observed_log: float | None
    expected_log: float | None  # trend + drivers + seasonality + common shock up to this step
    expected_low_log: float | None  # 95 %: the end-point variance (k·σ² + parameters) applied at step k
    expected_high_log: float | None
    contributions: list[PathContribution]
    residual_log: float | None  # observed − expected
    n_obs: int  # observations behind the period


class ExplanationSummaryOut(ApiModel):
    """A stored price explanation as a list row (GET /price-explanations): enough to find a run and open it."""

    id: str
    created_at: datetime
    dataset_id: str
    dataset_label: str | None
    data_class: str
    demo: bool
    product_key: str
    entity_id: str | None  # null: the market series
    entity_label: str | None
    price_type: str | None
    event_start: date
    event_end: date
    observed_change_pct: float | None
    expected_change_pct: float | None
    decomposition_valid: bool
    attribution_defensible: bool | None
    snapshot_id: str | None
    model_version: str


class ExplanationOut(ApiModel):
    id: str
    context: DataContext
    product_key: str
    entity_label: str | None
    event_start: date
    event_end: date
    observed_change_pct: float
    expected_change_pct: float | None
    residual_change_pct: float | None
    prediction_interval: Uncertainty | None
    decomposition_valid: bool
    factors: list[FactorOut]
    unavailable_variables: list[dict[str, str]]  # factor -> exact missing source
    benchmark: dict[str, object]
    diagnostics: dict[str, float | str | None]
    model_version: str
    limitations: list[str]
    path: list[ExplanationPathStep] = []  # base to end period; runs stored before it carry none
    base_price: float | None = None  # the base period's price: path values map to prices as base · e^log
    unit_label: str | None = None  # the series' price unit
    # Decision 42: the unit's stored Market DNA parameter set known by the event start (GET /market-dna/parameters),
    # recorded so readers compare it with this run; the run's own model is estimated independently. None for the
    # market median or a unit without a stored set.
    dna_parameter_set_id: str | None = None
    model_comparison: list[ModelScore] = Field(default_factory=list)
    # Attributing the move to drivers is defensible only when they forecast better than drift out of sample; otherwise
    # the waterfall is withheld with the reason (the expected path and its interval stay).
    attribution_defensible: bool = True
    attribution_note_uz: str | None = None


class MarketsQuery(StrictModel):
    dataset_id: str | None = None
    product_key: str | None = None
    region_id: str | None = None


class CompetitorsQuery(StrictModel):
    dataset_id: str | None = None
    product_key: str | None = None
    price_type: str | None = None


class DistrictObservationsQuery(StrictModel):
    dataset_id: str | None = None  # None: the only dataset with district observations
    product_key: str
    price_type: str | None = None  # required when the product has more than one price type
    region_id: str | None = None
    date_from: date | None = (
        None  # selects the periods that contain or follow it (a weekly period starts on Monday)
    )
    date_to: date | None = None


# ------------------------------------------------------------------------------------------------ decision history
# Directive 06 frame 4: a store's DNA drawn as its history of price decisions. Computed on the current snapshot, never
# stored. A store's own history comes only from posted prices or uploaded observations; a published range bound's
# history is the bound's ("e’lon qilingan chegara"); district or city averages never yield a store's policy (422
# aggregate_not_a_store).

DecisionOrigin = Literal[
    "uploaded", "synthetic_test", "public_source", "authorized_source", "computed_scenario"
]
SeriesKind = Literal["posted", "published_bound", "published_quote", "transaction"]


class DecisionHistoryQuery(StrictModel):
    dataset_id: str
    entity_id: str
    product_key: str
    price_type: str | None = None  # required when the entity has more than one price type of the product
    # Directive 07 scenario 13: read only the rows available by this date (xray.warehouse.asof: a stated lag, else the
    # end of the observation's period; a daily row of unknown lag is known the next day). None: the whole snapshot.
    as_of: date | None = None


class DecisionRow(ApiModel):
    """One original observation behind a figure; GET /sources/lineage resolves its file, line and sha256."""

    dataset_id: str
    observation_id: str
    obs_date: date
    price: str  # exact decimal as text
    file_id: str
    line: int


class FactorContext(ApiModel):
    """The same-day observed value of a factor next to a decision: context, never a cause."""

    factor_id: str
    obs_date: date
    value: float
    unit: str
    previous_date: date | None
    change_pct: float | None  # against the factor's previous observation
    dataset_id: str
    file_id: str
    line: int
    source_url: str | None = None


class PriceDecision(ApiModel):
    obs_date: date
    previous_date: date  # the adjacent grid period (a change is never measured across a gap)
    previous_price: float
    price: float
    change: float  # in the series' price unit
    change_pct: float
    direction: Literal["up", "down"]
    consecutive_rises: int  # rises in a row ending here (0 for a decrease)
    rise_started: date | None  # the first rise of that run
    rows: list[DecisionRow]
    usd_uzs: FactorContext | None = None


class DocumentedEvent(ApiModel):
    obs_date: date
    kind: str
    note_uz: str
    source: str
    rows: list[DecisionRow]


class ParallelPeer(ApiModel):
    entity_id: str
    entity_label: str
    change_pct: float
    same_owner: bool  # a verified sibling of the same owner: not an independent competitor
    rows: list[DecisionRow]


class HistoryPeriod(ApiModel):
    """One observed period of the unit's series on the decision grid: the price the decisions compare (the median of
    its rows) and the rows' observation ids (GET /sources/lineage opens them). Unobserved periods are absent."""

    period: date  # the period's latest observation date, as the decisions show it
    price: float
    observation_ids: list[str]
    # The first unobserved grid period before this one (a trading day, a week's Monday, a month's first day), or None
    # when the previous grid period was observed: a chart breaks its line there and never interpolates.
    missing_from: date | None


class ParallelMove(ApiModel):
    """Other units of the same dataset, product and price type that moved the same way in the same period: a
    checkable question for a specialist, never a finding."""

    obs_date: date
    direction: Literal["up", "down"]
    change_pct: float
    peers: list[ParallelPeer]
    peers_total: int  # peers that moved; `peers` lists at most 20
    independent_peers: int  # independent units (one verified owner = one unit) that moved the same way
    expected_same_way: float  # expected count by chance from each unit's own up/down rate
    p_value: float  # P(at least this many | independence), one-sided; reported only below 0.05 / decisions
    question_uz: str


class DecisionHistoryOut(ApiModel):
    context: DataContext
    origin: DecisionOrigin
    origin_label_uz: str
    series_kind: SeriesKind | None  # None only for an empty history of a product with several price types
    series_kind_label_uz: str
    entity_id: str
    entity_label: str
    owner_id: str | None  # verified owners only
    product_key: str
    price_type: str | None  # None only with series_kind None
    unit_label: str | None
    freq: Literal["day", "week", "month"]
    first_date: date | None
    last_date: date | None
    as_of: date | None  # the latest observation ("holati")
    stale: bool
    stale_reason_uz: str | None
    observations: int
    valid_intervals: int
    changes: int
    ups: int
    downs: int
    unchanged: int
    up_frequency: float | None
    up_frequency_ci: Uncertainty | None
    down_frequency: float | None
    down_frequency_ci: Uncertainty | None
    typical_step_pct: float | None  # median absolute non-zero move, at least 3 moves
    typical_step_abs: float | None
    median_up_pct: float | None
    median_down_pct: float | None
    decisions: list[PriceDecision]
    events: list[DocumentedEvent]
    parallel_moves: list[ParallelMove]
    model_version: str  # the Market DNA model the history is computed with
    limitations: list[str]
    periods: list[HistoryPeriod] = Field(default_factory=list)  # the series the decisions are read from
    requested_as_of: date | None = None  # the request's cutoff; staleness is measured at it
    # A cutoff whose availability rests on the period-end fallback or a lower-bound lag, or on a file received after
    # it, is a retrospective reconstruction (directive 07), labelled with its reasons.
    retrospective: bool = False
    retrospective_reasons_uz: list[str] = Field(default_factory=list)
