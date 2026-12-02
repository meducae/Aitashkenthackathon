"""Investigation Hypothesis Engine (directive 07): market events, the versioned hypothesis registry, evaluations with
two separate status dimensions, the relational evidence graph and evidence requests. DRAFT v1 by session
`hypotheses` for the lead's audit (README decision 26); tables are a lead migration (CONTRACTS.md, "Hypotheses").

Endpoints (/api/v1). Case rules: reads need case membership or `cases.read_all`; writes need `cases.edit` and
membership; a closed case is read-only (409 case_closed).
  GET  /hypotheses/registry                              list[HypothesisDefinitionOut]           market.read
  GET  /hypotheses/registry/{hypothesis_id}              HypothesisDefinitionOut (every version)  market.read
  POST /market-events/normalize                          MarketEventSource -> MarketEvent (preview, not stored)
                                                                                                  market.read
  POST /cases/{id}/market-events                         MarketEventSource -> MarketEvent (stored on the case)
  GET  /cases/{id}/market-events                         list[MarketEvent]
  GET  /cases/{id}/market-events/{event_id}/observed-expected?run_id=   ObservedExpected (workspace region 2)
  POST /cases/{id}/hypotheses/evaluate                   EvaluateRequest -> HypothesisRunOut (201), or JobRef (202)
                                                         when background=true (job `hypotheses.evaluate`)
  POST /cases/{id}/hypotheses/recalculate                RecalculateRequest -> HypothesisRunOut (a new run; the
                                                         earlier run and its evidence are never changed)
  GET  /cases/{id}/hypotheses?event_id=&run_id=          HypothesisMatrix (latest run of the event by default)
  GET  /cases/{id}/hypotheses/{hypothesis_id}?event_id=  list[HypothesisEvaluation], newest first (history)
  GET  /cases/{id}/hypothesis-runs?event_id=             list[HypothesisRunSummary], newest first
  GET  /hypothesis-evaluations/{evaluation_id}           HypothesisEvaluation
  GET  /hypothesis-evaluations/{evaluation_id}/evidence  EvidenceGraph restricted to that evaluation
  GET  /cases/{id}/evidence-graph?run_id=                EvidenceGraph of a run (latest by default)
  GET  /cases/{id}/missing-evidence?run_id=              list[EvidenceRequest] whose availability is not
                                                         `available_in_snapshot`
  GET  /cases/{id}/recommended-actions?run_id=           RecommendedActions (ranked evidence requests and
                                                         analytical actions)
  POST /cases/{id}/hypotheses/evidence                   AnalystEvidenceCreate -> EvidenceItem (an authorized
                                                         record; marks the affected hypotheses for recalculation)
  POST /evidence-requests/{request_id}/review            EvidenceRequestReview -> EvidenceRequest (history kept)
  POST /hypothesis-evaluations/{evaluation_id}/review    EvaluationReview -> HypothesisEvaluation (an analyst
                                                         note or decision; never changes the assessment)
  POST /hypothesis-evaluations/{evaluation_id}/counterfactual   -> CounterfactualSpec (a prefilled, editable
                                                         ScenarioSpecV1; runs go through /simulation/*)
  POST /hypothesis-evaluations/{evaluation_id}/counterfactual/compare   CounterfactualCompareRequest ->
                                                         CounterfactualComparison (stored, simulation_output)
  GET  /cases/{id}/hypotheses/report?run_id=             HypothesisReport (structured; the case report embeds it)

Problem codes: 404 case_not_found, market_event_not_found, hypothesis_not_found, hypothesis_run_not_found,
hypothesis_evaluation_not_found, evidence_request_not_found; 409 case_closed, run_superseded_input (recalculate of a run that is not
the event's latest); 422 mixed_data_class (an event, factor or record of another class family than the case: the
investigations service's code), event_untraceable (no source observations), invalid_event_window, unknown_product_key, price_type_required,
synthetic_requires_evaluation_mode, invalid_evidence_record.

Rules (directive 07, README decisions 17-26):
  * Two dimensions: `evaluation_status` says whether the method ran; `evidence_assessment` exists only when it ran
    (EVALUATED). Missing data is never evidence against a hypothesis. No probability, confidence percentage or score;
    evidence requests carry an ordinal rank and its reason.
  * Every number in an evaluation comes from a computed metric that names the evidence item (and so the analytical
    result and source observations) it came from. Evidence is structured records, never free model text.
  * The registry is versioned data (`server/src/xray/modules/hypotheses/registry/*.json`, seeded with its sha256):
    an evaluation names the hypothesis version and the methodology version it used.
  * Evaluations are deterministic: the same event, snapshot, as-of date, registry versions and analyst records give the
    same `result_sha256`. Data after `as_of` is never read (scenario 13). Runs and evidence are append-only.
  * Data classes are never mixed: an event, its case and its evidence stay in one class family (investigations'
    family()); an observed case refuses synthetic or simulated input (422 mixed_data_class), synthetic events run only
    in a case created as synthetic, and simulation output enters only as a counterfactual comparison.
  * Cases, members and the case event log belong to the investigations module (single writer of inv.*): this module
    calls its service for access checks and events and never writes inv.* itself.
  * Claude never changes an assessment state; the engine runs without the Anthropic key."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints, model_validator

from xray.contracts.analytics import StrictModel
from xray.contracts.dna import Uncertainty
from xray.contracts.investigations import UserRef
from xray.contracts.simulation import ScenarioSpecV1, ShockTarget
from xray.core.schemas import ApiModel, DecimalStr, Provenance

HYPOTHESES_CONTRACT_VERSION = "hypotheses.v1"
MAX_OBSERVATION_IDS = 500  # per list; the *_count field always gives the full number

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
HypothesisId = Annotated[str, StringConstraints(pattern=r"^H[0-9]{2}$")]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]

# ------------------------------------------------------------------------------------------------------ events

EventType = Literal[
    "sudden_price_increase",
    "persistent_price_increase",
    "structural_change_point",
    "repeated_parallel_movement",
    "abnormal_benchmark_deviation",
    "offered_supply_reduction",
    "unusual_auction_premium",
    "regional_price_divergence",
    "wholesale_retail_divergence",
    "unusual_price_decrease",
    "data_integrity_anomaly",
    "analyst_interval",
    "simulated_scenario",
]
EventOrigin = Literal[
    "surveillance_signal", "surveillance_episode", "screening_signal", "analyst_interval", "simulation_run"
]
MarketType = Literal["exchange", "wholesale", "retail"]
ObservationFrequency = Literal["day", "week", "month"]
# Directive 07: "differentiate wholesale, retail, transaction, quotation, initial auction and aggregate prices".
PriceClass = Literal[
    "transaction", "quotation", "initial_auction", "range_bound", "retail", "aggregate", "simulated"
]
PRICE_CLASS_OF_TYPE: dict[str, str] = {
    "executed": "transaction",
    "avg_transaction": "transaction",
    "weighted_avg": "transaction",
    "receipt_line": "transaction",
    "exchange_quote": "quotation",
    "listed": "quotation",
    "initial_offered": "initial_auction",
    "range_min": "range_bound",
    "range_max": "range_bound",
    "retail_shelf": "retail",
    "average_market": "aggregate",
    "district_average": "aggregate",
    "simulated": "simulated",
}
EvaluationMode = Literal["observed", "synthetic_evaluation", "simulation"]
DataQualityStatus = Literal["passed", "passed_with_limitations", "failed", "not_checked"]
OwnerVerification = Literal["verified", "partly_verified", "not_verified", "aggregate"]


class MarketEventSource(StrictModel):
    """What to normalize. Exactly one origin with its reference; an analyst interval names the series itself."""

    origin: EventOrigin
    signal_id: str | None = None  # surveillance_signal | screening_signal
    episode_id: str | None = None  # surveillance_episode
    simulation_run_id: str | None = None  # simulation_run (mode simulation)
    # analyst_interval (and optional overrides of the series for a signal that covers several):
    dataset_id: str | None = None
    product_key: str | None = None
    price_type: str | None = None
    entity_ids: list[str] = Field(default_factory=list, max_length=50)  # empty: the market (median) series
    observation_start: date | None = None
    observation_end: date | None = None
    baseline_start: date | None = None  # default: the last observation before observation_start
    event_type: EventType | None = None  # analyst_interval: default "analyst_interval"
    mode: EvaluationMode = "observed"  # synthetic data needs mode synthetic_evaluation (scenario 9)
    note: Annotated[str, StringConstraints(max_length=2000)] | None = None

    @model_validator(mode="after")
    def _reference(self) -> MarketEventSource:
        need = {
            "surveillance_signal": self.signal_id,
            "screening_signal": self.signal_id,
            "surveillance_episode": self.episode_id,
            "simulation_run": self.simulation_run_id,
        }
        if self.origin in need and not need[self.origin]:
            raise ValueError(f"origin {self.origin} needs its reference id")
        if self.origin == "analyst_interval":
            missing = [
                f
                for f in ("dataset_id", "product_key", "observation_start", "observation_end")
                if getattr(self, f) is None
            ]
            if missing:
                raise ValueError(f"analyst_interval needs {', '.join(missing)}")
        if self.observation_start and self.observation_end and self.observation_start > self.observation_end:
            raise ValueError("observation_start is after observation_end")
        return self


class EventOriginRef(ApiModel):
    origin: EventOrigin
    signal_id: str | None = None
    signal_key: str | None = None
    episode_id: str | None = None
    episode_key: str | None = None
    screening_run_id: str | None = None
    simulation_run_id: str | None = None
    rule_version: str | None = None


class BaselinePeriod(ApiModel):
    start: date
    end: date
    definition_uz: str  # e.g. "hodisadan oldingi oxirgi kuzatuv"


class DateRange(ApiModel):
    start: date
    end: date


class ObservationCoverage(ApiModel):
    observed: int  # observations of the event series inside [baseline start, observation_end]
    expected: int | None  # trading days / weeks / months the calendar expects; None without a calendar
    missing: int | None
    calendar_id: str | None
    calendar_basis: str | None  # official_schedule | weekday_rule | observed_activity
    gaps: list[DateRange] = Field(default_factory=list)


class RegistryEntryRef(ApiModel):
    """The regulatory registry position the product belongs to (obs.monitored_products), with its legal source."""

    registry_id: str  # exchange_listed (Registry A) | essential_goods (Registry B)
    entry_id: str
    position: str
    official_name: str
    entry_status: str
    document_version_id: str


class DatasetVersion(ApiModel):
    dataset_id: str
    data_class: Provenance
    snapshot_id: str | None
    source_files: list[dict[str, str]] = Field(default_factory=list)  # file_id, name, sha256


class GeographicMarket(ApiModel):
    """Decision 22: a district is not a market. The definition says what the id is and what it is not."""

    market_id: str | None  # e.g. "district:toshkent_shahri:mirobod" or "exchange:uzex"; None when undefined
    region_id: str | None
    district: str | None
    definition_uz: str


class MarketEvent(ApiModel):
    event_id: str
    contract_version: str = HYPOTHESES_CONTRACT_VERSION
    case_id: str | None  # None for a preview
    event_type: EventType
    source: EventOriginRef
    mode: EvaluationMode
    # what
    product_id: str
    product_key: str
    product_label: str
    product_specification: dict[str, Any]  # norm.product_keys.spec plus spec_label as observed
    # The directive's regulatory_product_entry_id; one product can sit in both registries.
    regulatory_entries: list[RegistryEntryRef]
    market_type: MarketType
    price_type: str
    price_class: PriceClass
    currency: str
    unit: str
    price_unit_label: str
    # who and where
    enterprise_ids: list[str]  # obs entity ids (codes for synthetic and simulated entities)
    enterprise_labels: list[str]  # display labels as the snapshot gives them (codes, never invented names)
    independent_owner_ids: list[str]  # verified owners only; unverified owners are never listed here
    owner_verification: OwnerVerification
    geographic_market: GeographicMarket
    # when and how much
    observation_start: date
    observation_end: date
    duration_days: int
    baseline_period: BaselinePeriod
    observation_frequency: ObservationFrequency
    price_before: DecimalStr
    price_after: DecimalStr
    absolute_change: DecimalStr
    percentage_change: float  # R_observed = 100 * (P_end / P_start - 1), never a sum of period changes
    # lineage
    source_dataset_ids: list[str]
    source_dataset_versions: list[DatasetVersion]
    source_observation_ids: list[str] = Field(default_factory=list, max_length=MAX_OBSERVATION_IDS)
    source_observation_count: int
    data_origin: Provenance
    data_quality_status: DataQualityStatus
    data_quality_notes: list[str]
    observation_coverage: ObservationCoverage
    detector_version: str | None  # the rule or method version of the signal or episode; None for an interval
    detection_configuration: dict[str, Any]  # thresholds and parameters the detector used, as stored
    snapshot_id: str
    note: str | None = None
    created_by: UserRef | None = None
    created_at: datetime | None = None


# ------------------------------------------------------------------------------------------------------ registry

HypothesisStatusOfVersion = Literal["active", "retired"]
RequirementKind = Literal[
    "observation", "history", "factor", "entity", "ownership", "document", "location", "calendar"
]
Availability = Literal[
    "available_in_snapshot",  # the data is in the current snapshot for this event
    "public_source_not_ingested",  # an open source exists but is not loaded (named in the request)
    "requires_authorization",  # exists only under an authorization the platform does not have
    "analyst_can_provide",  # an authorized analyst can attach it (document, record)
    "not_in_platform",  # no known source
]


class RequirementSpec(ApiModel):
    requirement_id: str  # stable within a hypothesis, e.g. "H01.R2"
    kind: RequirementKind
    label_uz: str
    rule_uz: str  # the exact condition, with its thresholds
    parameters: dict[str, float | int | str | bool | None] = Field(default_factory=dict)


class EvidenceRequestTemplate(ApiModel):
    """Registry data from which the action planner derives requests. A request exists only when its prerequisite is
    unmet or its test is unresolved for a concrete event; nothing is generated because it sounds convincing."""

    template_id: str  # e.g. "H12.procurement_invoices"
    requirement_id: str  # the prerequisite it would satisfy
    requested_evidence_uz: str
    reason_uz: str
    expected_value_uz: str
    distinguishes: list[HypothesisId]  # hypotheses whose assessment the evidence can change
    default_availability: Availability
    operational_relevance: int = Field(ge=1, le=3)  # 3: decides the case's next step
    practical_availability: int = Field(ge=1, le=3)  # 3: obtainable now


class HypothesisVersionOut(ApiModel):
    hypothesis_id: HypothesisId
    version: str  # semver of this definition
    methodology_version: str  # the engine-wide methodology document version it follows
    status: HypothesisStatusOfVersion
    family: str  # cost | currency | macro | supply | demand | commercial | product | ownership | geography |
    #              coordination | enterprise | auction | data_quality
    title_uz: str
    title_en: str
    mechanism_uz: str
    applicable_event_types: list[EventType]
    applicable_market_types: list[MarketType]
    required_observations: list[RequirementSpec]
    minimum_data_requirements: list[RequirementSpec]
    time_granularity: list[ObservationFrequency]
    expected_implications_uz: list[str]
    method_id: str
    method_version: str
    testing_methodology_uz: str
    supporting_conditions_uz: list[str]
    contradicting_conditions_uz: list[str]
    known_confounders_uz: list[str]
    alternative_hypothesis_ids: list[HypothesisId]
    falsification_conditions_uz: list[str]
    applicability_restrictions_uz: list[str]
    evidence_request_templates: list[EvidenceRequestTemplate]
    counterfactual_mechanism: ShockTarget | None  # how the simulator can reproduce the mechanism, if it can
    gates: list[HypothesisId] = Field(default_factory=list)  # hypotheses this one gates (H07, H14)
    content_sha256: Sha256  # of the canonical definition JSON
    created_at: datetime | None = None


class HypothesisDefinitionOut(ApiModel):
    hypothesis_id: HypothesisId
    family: str
    title_uz: str
    current_version: str
    versions: list[HypothesisVersionOut]  # newest first


# ------------------------------------------------------------------------------------------------------ evaluations

EvaluationStatus = Literal["NOT_APPLICABLE", "NOT_EVALUATED", "INSUFFICIENT_DATA", "EVALUATED", "FAILED"]
EvidenceAssessment = Literal[
    "SUPPORTING_EVIDENCE",
    "CONSISTENT_WITH_AVAILABLE_DATA",
    "MIXED_EVIDENCE",
    "CONTRADICTING_EVIDENCE",
    "INCONCLUSIVE",
]
EVALUATION_STATUS_LABELS_UZ: dict[str, str] = {
    "NOT_APPLICABLE": "Qo‘llanmaydi",
    "NOT_EVALUATED": "Baholanmagan",
    "INSUFFICIENT_DATA": "Ma’lumot yetarli emas",
    "EVALUATED": "Baholandi",
    "FAILED": "Hisob xatosi",
}
EVIDENCE_ASSESSMENT_LABELS_UZ: dict[str, str] = {
    "SUPPORTING_EVIDENCE": "Qo‘llab-quvvatlovchi dalil bor",
    "CONSISTENT_WITH_AVAILABLE_DATA": "Mavjud ma’lumotga zid emas",
    "MIXED_EVIDENCE": "Dalillar aralash",
    "CONTRADICTING_EVIDENCE": "Mavjud ma’lumot zid",
    "INCONCLUSIVE": "Xulosa chiqarib bo‘lmaydi",
}
TestOutcome = Literal["supports", "consistent", "contradicts", "inconclusive", "not_run"]
RelationshipType = Literal[
    "SUPPORTS",
    "CONTRADICTS",
    "CONSISTENT_WITH",
    "REQUIRES",
    "DEPENDS_ON",
    "ALTERNATIVE_TO",
    "DERIVED_FROM",
    "UNRESOLVED",
]


class DataRequirementState(ApiModel):
    requirement_id: str
    label_uz: str
    met: bool
    detail_uz: str  # what was found (dataset, rows, period) or exactly what is missing
    availability: Availability


class AnalyticalTestResult(ApiModel):
    test_id: str  # e.g. "H01.pass_through"
    label_uz: str
    method_id: str
    method_version: str
    outcome: TestOutcome
    # Every value shown in the workspace is also a ComputedMetric.
    statistics: dict[str, float | int | str | bool | None]
    reason_uz: str
    evidence_ids: list[str]


class ComputedMetric(ApiModel):
    name: str
    label_uz: str
    value: float | int | str | bool | None
    unit: str | None = None
    interval: Uncertainty | None = None
    evidence_id: str  # the evidence item (analytical result) the value comes from


class UncertaintyItem(ApiModel):
    kind: Literal[
        "prediction_interval",
        "parameter_interval",
        "sensitivity_range",
        "model_disagreement",
        "data_coverage",
        "unidentified_factor",
        "simulation_range",  # never mixed up with a statistical prediction interval
    ]
    label_uz: str
    low: float | None = None
    high: float | None = None
    level: float | None = None
    unit: str | None = None
    note_uz: str | None = None
    evidence_id: str | None = None


class EvidenceLink(ApiModel):
    evidence_id: str
    relationship: RelationshipType
    # The same item also counts for these hypotheses.
    shared_with: list[HypothesisId] = Field(default_factory=list)
    independent: bool  # False when shared: never counted as a separate confirmation


class ModelReference(ApiModel):
    kind: Literal[
        "price_explanation", "lag_model", "seasonal_profile", "residual_correlation", "rule", "none"
    ]
    id: str | None  # e.g. the ana.explanation_runs id (GET /price-explanations/{id})
    model_version: str | None
    fit_window: DateRange | None = None
    diagnostics: dict[str, float | int | str | None] = Field(default_factory=dict)


class AnalyticalAction(ApiModel):
    action_id: str  # e.g. "rerun_with_window", "open_dna_profile", "test_in_simulator", "verify_upload"
    label_uz: str
    reason_uz: str
    hypothesis_ids: list[HypothesisId]
    parameters: dict[str, Any] = Field(default_factory=dict)


class HypothesisEvaluation(ApiModel):
    evaluation_id: str
    run_id: str
    investigation_id: str  # the case id
    event_id: str
    hypothesis_id: HypothesisId
    hypothesis_version: str
    methodology_version: str
    contract_version: str = HYPOTHESES_CONTRACT_VERSION
    title_uz: str
    mechanism_uz: str
    evaluation_status: EvaluationStatus
    evidence_assessment: EvidenceAssessment | None  # only when evaluation_status == EVALUATED
    status_reason_uz: str
    method_id: str
    method_version: str
    applicability_reason_uz: str
    # H07 / H14 results that stopped this evaluation.
    gated_by: list[HypothesisId] = Field(default_factory=list)
    required_data: list[DataRequirementState]
    available_data: list[str]  # requirement ids that were met
    missing_data: list[str]  # requirement ids that were not met
    supporting_evidence: list[EvidenceLink]
    contradicting_evidence: list[EvidenceLink]
    consistent_evidence: list[EvidenceLink]
    unresolved_evidence: list[EvidenceLink]
    tests: list[AnalyticalTestResult]
    computed_metrics: list[ComputedMetric]
    benchmark_reference: dict[str, Any] | None
    model_reference: ModelReference | None
    uncertainty: list[UncertaintyItem]
    observation_coverage: ObservationCoverage | None
    confounding_factors_uz: list[str]
    competing_hypothesis_ids: list[HypothesisId]
    limitations_uz: list[str]
    recommended_evidence_requests: list[str]  # evidence request ids of this run
    recommended_analytical_actions: list[AnalyticalAction]
    source_observation_ids: list[str] = Field(default_factory=list, max_length=MAX_OBSERVATION_IDS)
    source_observation_count: int
    source_dataset_versions: list[DatasetVersion]
    data_origin: Provenance
    mode: EvaluationMode
    as_of: date
    snapshot_id: str
    execution_timestamp: datetime
    result_sha256: Sha256  # canonical result without ids and timestamps: equal inputs give equal hashes
    reviews: list[EvaluationReviewOut] = Field(default_factory=list)

    @model_validator(mode="after")
    def _two_dimensions(self) -> HypothesisEvaluation:
        if (self.evaluation_status == "EVALUATED") != (self.evidence_assessment is not None):
            raise ValueError("evidence_assessment is set exactly when evaluation_status is EVALUATED")
        return self


class EvaluationReview(StrictModel):
    kind: Literal["note", "accepted_for_case", "disputed", "needs_rerun"]
    note: Text


class EvaluationReviewOut(ApiModel):
    id: str
    kind: str
    note: str
    created_by: UserRef
    created_at: datetime


# ------------------------------------------------------------------------------------------------------ evidence graph

EvidenceKind = Literal[
    "source_observations",  # the event's own observation set (lineage per row)
    "analytic_result",  # an AnalyticResult or a stored analysis (explanation run, DNA profile, signal)
    "model_estimate",  # an estimated model term (contribution, coefficient, residual)
    "quality_check",  # a deterministic integrity or comparability check
    "analyst_record",  # an authorized record attached by an analyst (document sha256, structured rows)
    "assumption",  # a stated assumption (simulation parameters), never observed evidence
    "simulation_comparison",  # simulated vs observed paths (simulation_output)
]
EpistemicType = Literal["observed", "model_estimate", "assumption", "synthetic_evaluation", "simulation"]
NodeType = Literal[
    "market_event", "hypothesis", "analytical_test", "evidence", "source_observation", "investigation_action"
]


class OpenRef(ApiModel):
    """How the workspace opens the original: lineage of observations, a stored analysis or a case record."""

    kind: Literal[
        "lineage",
        "price_explanation",
        "dna_profile",
        "signal",
        "episode",
        "case_evidence",
        "simulation_run",
        "none",
    ]
    id: str | None = None
    dataset_id: str | None = None
    observation_ids: list[str] = Field(default_factory=list, max_length=MAX_OBSERVATION_IDS)


class EvidenceItem(ApiModel):
    evidence_id: str
    run_id: str | None  # None for an analyst record (it belongs to the case, and runs reference it)
    case_id: str
    kind: EvidenceKind
    epistemic_type: EpistemicType
    data_class: Provenance
    title_uz: str
    # The structured content; units of numeric values in `units`.
    values: dict[str, float | int | str | bool | None]
    units: dict[str, str] = Field(default_factory=dict)
    dataset_id: str | None
    dataset_version: DatasetVersion | None
    observation_ids: list[str] = Field(default_factory=list, max_length=MAX_OBSERVATION_IDS)
    observation_count: int = 0
    observation_period: DateRange | None
    method_id: str | None
    method_version: str | None
    model_version: str | None
    parameters: dict[str, Any] = Field(default_factory=dict)
    limitations_uz: list[str] = Field(default_factory=list)
    # Identical analytical inputs give the same key: how evidence shared across hypotheses is found.
    shared_key: str
    used_by: list[HypothesisId]  # hypotheses whose evaluation links to this item
    open_ref: OpenRef
    content_sha256: Sha256
    created_by: UserRef | None = None
    created_at: datetime | None = None


class NodeRef(ApiModel):
    node_type: NodeType
    # Event id, hypothesis id, "<hypothesis_id>:<test_id>", evidence id, observation id or request id.
    node_id: str


class EvidenceRelationship(ApiModel):
    relationship_id: str
    run_id: str
    source: NodeRef
    target: NodeRef
    relationship: RelationshipType
    hypothesis_id: HypothesisId | None
    note_uz: str | None = None


class GraphNode(ApiModel):
    ref: NodeRef
    label_uz: str
    status: str | None = None  # evaluation status, test outcome, request review status
    data_class: Provenance | None = None


class SharedEvidence(ApiModel):
    evidence_id: str
    hypothesis_ids: list[HypothesisId]
    note_uz: str  # "bitta dalil: mustaqil tasdiq sifatida qayta sanalmaydi"


class EvidenceGraph(ApiModel):
    case_id: str
    run_id: str
    event_id: str
    nodes: list[GraphNode]
    relationships: list[EvidenceRelationship]
    evidence: list[EvidenceItem]
    shared_evidence: list[SharedEvidence]


# ------------------------------------------------------------------------------------------------------ requests

RequestReviewStatus = Literal[
    "proposed", "requested", "received", "under_review", "accepted", "rejected", "not_needed"
]


class RequestEventOut(ApiModel):
    at: datetime
    actor: UserRef | None
    from_status: RequestReviewStatus | None
    to_status: RequestReviewStatus
    note: str | None
    evidence_id: str | None  # the attached record, when one was attached


class EvidenceRequest(ApiModel):
    request_id: str
    request_key: str  # stable across runs: event + template; a recalculation keeps the review history
    case_id: str
    run_id: str  # the run that (last) derived it
    event_id: str
    template_id: str
    requested_evidence_uz: str
    reason_uz: str
    hypothesis_ids: list[HypothesisId]  # related hypotheses; the first one derived it
    requirement_id: str
    test_id: str | None
    expected_value_uz: str
    distinguishes: list[HypothesisId]
    required_period: DateRange
    required_product_specification: dict[str, Any]  # product key, label, spec, unit
    relevant_enterprise_ids: list[str]
    current_availability: Availability
    review_status: RequestReviewStatus
    priority_rank: int  # ordinal within the run (1 first); a rank, never a probability
    priority_reason_uz: str
    priority_components: dict[str, int]  # distinguishing (count), operational (1-3), availability (1-3)
    history: list[RequestEventOut]
    created_at: datetime
    updated_at: datetime


class EvidenceRequestReview(StrictModel):
    to: RequestReviewStatus
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] | None = None
    evidence_id: str | None = None  # an analyst record (POST /cases/{id}/hypotheses/evidence) that answers it


class RecommendedActions(ApiModel):
    case_id: str
    run_id: str
    evidence_requests: list[EvidenceRequest]  # by priority_rank
    analytical_actions: list[AnalyticalAction]
    note_uz: str  # "Tizim korxonalarga murojaat qilmaydi va qaror chiqarmaydi; harakatlar vakolatli xodim tomonidan."


# ------------------------------------------------------------------------------------------------------ analyst records


class PromotionRecord(StrictModel):
    kind: Literal["promotion"] = "promotion"
    entity_id: str
    product_key: str
    regular_price: float = Field(gt=0)
    promotional_price: float = Field(gt=0)
    promotion_start: date
    promotion_end: date


class CostRecord(StrictModel):
    kind: Literal["cost"] = "cost"
    entity_id: str
    product_key: str | None = None
    cost_item: Literal["procurement", "inventory", "logistics", "operating"]
    period_start: date
    period_end: date
    change_pct: float  # documented change of the cost item over the period, in percent


class OwnershipRecord(StrictModel):
    kind: Literal["ownership"] = "ownership"
    entity_id: str
    owner_id: str
    relation: Literal["branch_of", "parent_subsidiary", "common_owner", "same_beneficial_owner"]


class LocationRecord(StrictModel):
    kind: Literal["location"] = "location"
    entity_id: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    district: str | None = None


AnalystRecord = Annotated[
    PromotionRecord | CostRecord | OwnershipRecord | LocationRecord, Field(discriminator="kind")
]


class DocumentRef(StrictModel):
    name: ShortText
    sha256: Sha256
    url: Annotated[str, StringConstraints(max_length=2000)] | None = None
    retrieved_at: datetime | None = None


class AnalystEvidenceCreate(StrictModel):
    """An authorized record. It never changes an earlier run; it enters the next run of the hypotheses it names."""

    event_id: str
    title: ShortText
    data_class: Provenance  # must be in the case's class family (422 mixed_data_class)
    hypothesis_ids: list[HypothesisId] = Field(min_length=1, max_length=14)
    request_id: str | None = None  # the evidence request it answers
    document: DocumentRef | None = None
    records: list[AnalystRecord] = Field(default_factory=list, max_length=500)
    # The analyst states the record was checked against its source; unverified records are context only.
    verified: bool
    note: Annotated[str, StringConstraints(max_length=4000)] | None = None


# ------------------------------------------------------------------------------------------------------ runs


class EvaluateRequest(StrictModel):
    event_id: str
    hypothesis_ids: list[HypothesisId] = Field(default_factory=list, max_length=14)  # empty: every active one
    as_of: date | None = None  # default: the event's observation_end; never earlier than it
    background: bool = False


class RecalculateRequest(StrictModel):
    run_id: str
    # Empty: the hypotheses affected by records added since the run.
    hypothesis_ids: list[HypothesisId] = Field(default_factory=list, max_length=14)
    reason: Text


RunTrigger = Literal["initial", "recalculate", "evidence_update", "snapshot_update", "registry_update"]


class HypothesisRunSummary(ApiModel):
    run_id: str
    case_id: str
    event_id: str
    parent_run_id: str | None
    trigger: RunTrigger
    mode: EvaluationMode
    snapshot_id: str
    as_of: date
    registry_versions: dict[str, str]  # hypothesis id -> version used
    methodology_version: str
    analyst_evidence_ids: list[str]  # the records that entered this run
    status: Literal["succeeded", "failed"]
    stale: bool  # dependency-aware invalidation: a newer snapshot, registry version or record affects it
    stale_reasons_uz: list[str]
    created_by: UserRef | None
    created_at: datetime


class HypothesisRunOut(HypothesisRunSummary):
    evaluations: list[HypothesisEvaluation]


class MatrixRow(ApiModel):
    evaluation_id: str
    hypothesis_id: HypothesisId
    hypothesis_version: str
    title_uz: str
    mechanism_uz: str
    family: str
    evaluation_status: EvaluationStatus
    evidence_assessment: EvidenceAssessment | None
    status_reason_uz: str
    supporting_evidence_ids: list[str]
    contradicting_evidence_ids: list[str]
    shared_evidence_ids: list[str]
    missing_data: list[DataRequirementState]
    method_id: str
    method_version: str
    competing_hypothesis_ids: list[HypothesisId]
    gated_by: list[HypothesisId]
    next_request_id: str | None  # the best-ranked evidence request of this hypothesis
    data_origin: Provenance


class HypothesisMatrix(ApiModel):
    case_id: str
    event: MarketEvent
    run: HypothesisRunSummary | None  # None: never evaluated
    rows: list[MatrixRow]  # registry order (H01..H14)
    note_uz: str  # "Baholash — tahlil uchun yo‘nalish; huquqbuzarlik xulosasi emas. Ehtimollik berilmaydi."


# ------------------------------------------------------------------------------------------------------ region 2


class SeriesPoint(ApiModel):
    date: date
    value: float
    observation_id: str | None  # opens /sources/lineage; None for a computed point


class FactorPoint(ApiModel):
    date: date
    factor: str  # usd_uzs | wholesale_price | ...
    value: float
    unit: str
    dataset_id: str
    data_class: Provenance


class ExpectedMovement(ApiModel):
    """Event-level expected change from the base to the end date (the explanation run's model). A per-date
    expected path is not published by the explanation engine yet; the workspace never draws one it was not given."""

    base_date: date
    end_date: date
    expected_change_pct: float
    interval: Uncertainty  # prediction interval in percent at `level`
    residual_change_pct: float
    residual_z: float | None
    model: ModelReference


class ObservedExpected(ApiModel):
    case_id: str
    event_id: str
    run_id: str | None
    price_type: str
    unit: str
    freq: ObservationFrequency
    data_class: Provenance
    observed: list[SeriesPoint]
    event_markers: list[dict[str, Any]]  # {date, kind: baseline|start|end|signal, label_uz}
    expected: ExpectedMovement | None
    expected_unavailable_reason_uz: str | None  # set exactly when expected is None
    factor_timeline: list[FactorPoint]


# ------------------------------------------------------------------------------------------------------ counterfactual


class AssumptionOut(ApiModel):
    path: str  # dotted path in the scenario spec, e.g. "shocks[0].value"
    value: float | int | str | None
    source: Literal["observed", "estimated", "assumption"]
    evidence_id: str | None
    note_uz: str


class CounterfactualSpec(ApiModel):
    evaluation_id: str
    hypothesis_id: HypothesisId
    mechanism: ShockTarget
    spec: ScenarioSpecV1  # editable; validated by POST /simulation/scenarios/{id}/validate
    assumptions: list[AssumptionOut]
    identification_note_uz: str  # reproduction shows plausibility under assumptions, never the actual cause
    data_class: Literal["simulation_output"] = "simulation_output"


class SimulatedPath(StrictModel):
    mechanism: str  # a ShockTarget or "baseline"
    run_id: str  # simulation run (class simulation_output)
    points: list[tuple[int, float]] = Field(min_length=2, max_length=1100)  # (day, cumulative % change)
    low: list[float] | None = None  # replicate band (simulation range, not a prediction interval)
    high: list[float] | None = None


class CounterfactualCompareRequest(StrictModel):
    paths: list[SimulatedPath] = Field(min_length=1, max_length=12)
    tolerance_pp: float = Field(default=1.0, gt=0, le=50)  # paths closer than this are not distinguishable


class MechanismFit(ApiModel):
    mechanism: str
    run_id: str
    rmse_pp: float
    end_change_diff_pp: float
    timing_diff_days: int | None
    within_tolerance: bool


class CounterfactualComparison(ApiModel):
    comparison_id: str
    evaluation_id: str
    observed_event_id: str
    fits: list[MechanismFit]
    equivalent_groups: list[list[str]]  # mechanisms the observed path cannot tell apart
    identification_limited: bool
    note_uz: str
    data_class: Literal["simulation_output"] = "simulation_output"
    created_at: datetime


# ------------------------------------------------------------------------------------------------------ report


class HypothesisReport(ApiModel):
    case_id: str
    run: HypothesisRunSummary
    event: MarketEvent
    matrix: list[MatrixRow]
    evidence: list[EvidenceItem]
    shared_evidence: list[SharedEvidence]
    evidence_requests: list[EvidenceRequest]
    data_classes: list[Provenance]
    limitations_uz: list[str]
    disclaimer_uz: str  # signals are leads, not findings; no probabilities; not a state service
    generated_at: datetime


HypothesisEvaluation.model_rebuild()
