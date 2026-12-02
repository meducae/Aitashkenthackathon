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

Rules: every parameter carries full provenance and a status; partial profiles are allowed and fictional values are
never filled in; aggregate profiles are never shown as an enterprise's; daily rigidity is never estimated from
monthly data; pass-through models are validated out of sample; decompositions are in log space without double
counting correlated drivers; every alternative explanation gets one evidence state."""

from __future__ import annotations

from datetime import date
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


class MarketsQuery(StrictModel):
    dataset_id: str | None = None
    product_key: str | None = None
    region_id: str | None = None


class CompetitorsQuery(StrictModel):
    dataset_id: str | None = None
    product_key: str | None = None
    price_type: str | None = None
