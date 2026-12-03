"""Investigation Hypothesis Engine (directive 07): market events, the versioned hypothesis registry, evaluations with
two separate status dimensions, the relational evidence graph and evidence requests. Contract v1 by session
`hypotheses`, revised after the audit (xray-review, lead decisions); tables in schema `hyp` (migration 0009).

Endpoints (/api/v1). Case rules (investigations.api, the single writer of inv.*): reads need case membership or
`cases.read_all`; writes need `cases.edit` and membership; a closed case is read-only (409 case_closed). Lists are
`Page[T]` (limit <= 100, offset).
  GET  /hypotheses/registry                              list[HypothesisDefinitionOut]           market.read
  GET  /hypotheses/registry/{hypothesis_id}              HypothesisDefinitionOut (every version)  market.read
  POST /market-events/normalize                          MarketEventSource -> MarketEvent (preview, not stored)
                                                                                                  market.read
  POST /cases/{id}/market-events                         MarketEventSource -> MarketEvent (stored on the case)
  GET  /cases/{id}/market-events                         Page[MarketEvent]
  GET  /cases/{id}/market-events/{event_id}/observed-expected?run_id=   ObservedExpected (workspace region 2)
  POST /cases/{id}/hypotheses/evaluate                   EvaluateRequest -> HypothesisRunOut (201), or JobRef (202)
                                                         when background=true (job `hypotheses.evaluate`, snapshot
                                                         pinned at enqueue)
  POST /cases/{id}/hypotheses/recalculate                RecalculateRequest -> HypothesisRunOut (a new run on the
                                                         parent's snapshot by default; the earlier run and its
                                                         evidence are never changed)
  GET  /cases/{id}/hypotheses?event_id=&run_id=          HypothesisMatrix (latest run of the event by default)
  GET  /cases/{id}/hypotheses/{hypothesis_id}?event_id=  Page[HypothesisEvaluation], newest first (history)
  GET  /cases/{id}/hypothesis-runs?event_id=             Page[HypothesisRunSummary], newest first
  GET  /hypothesis-evaluations/{evaluation_id}           HypothesisEvaluation
  GET  /hypothesis-evaluations/{evaluation_id}/evidence  EvidenceGraph restricted to that evaluation
  GET  /cases/{id}/evidence-graph?event_id=&run_id=      EvidenceGraph of a run (default: as the matrix, the latest
                                                         run of the event, by default the case's latest event)
  GET  /cases/{id}/missing-evidence?event_id=&run_id=    list[EvidenceRequest] of that run whose availability is
                                                         not `available_in_snapshot`
  GET  /cases/{id}/recommended-actions?event_id=&run_id= RecommendedActions: the run's own request snapshot (rank,
                                                         reason, availability as derived then) with the current
                                                         review status and history
  POST /cases/{id}/hypothesis-records                    AnalystEvidenceCreate -> AnalystEvidenceOut (an
                                                         authorized record referencing case attachment evidence;
                                                         it enters the next run of the hypotheses it names)
  GET  /cases/{id}/hypothesis-records                    Page[AnalystEvidenceOut]
  POST /hypothesis-records/{record_id}/withdraw          AnalystEvidenceWithdraw -> AnalystEvidenceOut
  POST /evidence-requests/{request_id}/review            EvidenceRequestReview -> EvidenceRequest (history kept)
  POST /hypothesis-evaluations/{evaluation_id}/review    EvaluationReview -> HypothesisEvaluation (an analyst
                                                         note or decision; never changes the assessment)
  POST /hypothesis-evaluations/{evaluation_id}/counterfactual   -> CounterfactualSpec (a prefilled, editable
                                                         ScenarioSpecV1, stored with its sha256; runs go through
                                                         /simulation/*)
  POST /hypothesis-evaluations/{evaluation_id}/counterfactual/compare   CounterfactualCompareRequest (simulation
                                                         run ids only) -> CounterfactualComparison: the server loads
                                                         the paths from the simulation service and checks each run's
                                                         stored spec against a spec issued for this event
  GET  /cases/{id}/hypotheses/report?event_id=&run_id=   HypothesisReport (structured; the case report embeds it)

Problem codes: 404 case_not_found, market_event_not_found, hypothesis_not_found, hypothesis_run_not_found,
hypothesis_evaluation_not_found, evidence_request_not_found, analyst_record_not_found, counterfactual_spec_not_found,
simulation_run_not_found, signal_not_found (also for a signal the actor may not read), price_episode_not_found,
snapshot_not_found. An object in a case the actor may not see answers with the object's own 404 code, never
case_not_found. 409 case_closed, run_superseded_input (recalculate of a run that is not the event's latest),
record_withdrawn, invalid_request_transition (an evidence request review outside the allowed transitions);
422 signal_kind_not_an_event (the signal kind or direction maps to no event type), event_origin_not_available
(origin simulation_run: not built), demo_event_on_real_case (an event on
a demo dataset, decision 53, only on a demo case), mixed_data_class (an event, factor or record of another class family than the case: the
investigations service's code), event_untraceable (no source observations), invalid_event_window, unknown_product_key,
price_type_required (extra price_types: the series' eligible types, sorted, joined by ", "),
synthetic_requires_evaluation_mode, invalid_evidence_record (a record whose entity, product or
period does not belong to the event, or whose attachment is not evidence of this case), invalid_as_of, run_not_ready,
counterfactual_spec_mismatch, counterfactual_not_available (the hypothesis has no simulator mechanism); 429 evaluate_limit (at most 3 queued or running evaluation jobs and 30 runs per rolling
hour per user); 503 snapshot_missing (the snapshot's file is gone).

Rules (directive 07, README decisions 17-26, audit decisions):
  * Two dimensions: `evaluation_status` says whether the method ran; `evidence_assessment` exists only when it ran
    (EVALUATED). Missing data is never evidence against a hypothesis. No probability, confidence percentage or score:
    validators reject such terms, in English and Uzbek, in property names, metric names and labels, test ids, labels
    and statistics, evidence values and titles. The match is on word tokens: ball, score and their forms as whole
    words; words starting ehtimol, aybdor, kartel, probabilit, likelihood, guilt or cartel; "ishonch" or "confidence"
    alone or as "ishonch darajasi/bali", "confidence level/score". Cyrillic forms too: балл and its forms, words
    starting эҳтимол/эхтимол, вероятност, картел or айбдор, "ишонч" alone or as "ишонч даражаси".
    "ishonch oralig‘i", "confidence interval", ishonchli*, ballon* and z_score stay allowed.
    Evidence requests carry an ordinal rank and its reason.
  * Evidence independence (review N8): a link is dependent when its item and another link's item reach a common
    DERIVED_FROM ancestor (a model run, a factor series, a benchmark, a record). The event's own observation set is
    excluded as a common root: every item is computed about the event, so counting it would make every pair
    dependent. Two statistics computed only from the event series therefore show as independent although they read
    the same prices. `independent: true` means "no shared derived input beyond the event's observations", not
    statistically independent evidence: agreement between such statistics is weaker than agreement between methods
    that read different sources.
  * Every number in an evaluation comes from a computed metric that names the evidence item (and so the analytical
    result and source observations) it came from. Evidence is structured records, never free model text.
  * The registry is versioned data (`server/src/xray/modules/hypotheses/registry/definitions/*.json`, seeded with its
    sha256; versions are insert-only and a retirement is a recorded event). An evaluation names the hypothesis version
    and the methodology version; each evaluator's code METHOD_VERSION must equal the registry's method_version at
    seed time, and a run stores the code version and the versions of every reused service.
  * As-of (scenario 13): a run pins its snapshot (`snapshot_id`; recalculation defaults to the parent's, a newer
    snapshot is an explicit choice) and reads, inside it, only observations available by `as_of`
    (xray.warehouse.asof.available_from, one definition for every loader): obs_date + publication_lag_days when
    meta.dataset_publication states a lag; otherwise the end of the observation's own period (the next day, the next
    Monday, the next 1st), with the limitation "nashr sanasi noma’lum: davr tugashidan". Every reused method runs on
    that as-of view. Equal event, snapshot, as-of date, registry and method versions and analyst records give the
    same `result_sha256` on the same code version (floats enter the canonical form at 12 significant digits, values
    below 1e-12 as zero). The canonical form is used for hashing only; stored documents keep full values, and money in
    evidence values is a Decimal string (review N11).
  * Retrospective labelling (directive 07: future observations only in a clearly labelled retrospective analysis):
    an evaluation and its run carry `retrospective` and `retrospective_reasons_uz` when availability was decided by the
    period-end fallback or a lower-bound lag (the helper's retrospective_basis), when as_of is earlier than the
    retrieval date of a file used, or when an analyst record entered after as_of is used (a recalculation at the
    parent's as_of): such a record enters only with that reason. The workspace shows those results as "retrospektiv: e’lon sanasi noma’lum" or
    "retrospektiv qayta tiklash", never as a real-time figure. Each used file's retrieval date is stored with the run.
  * Runs are inserted on completion; runs, evaluations, evidence, relationships, request snapshots, records and
    reviews are append-only. Only an evidence request's review status changes, with its history kept.
  * Dependence: an evidence link is independent only when it shares no item and no DERIVED_FROM ancestor other than
    the event's own observation set (a model run, a signal, a driver series) with any other link, of the same
    hypothesis or another one. Evidence reached through a common source is never counted as separate confirmation.
  * Data classes are never mixed: an event, its case and its evidence stay in one class family (investigations'
    family()); an observed case refuses synthetic or simulated input (422 mixed_data_class), synthetic events run only
    in a case created as synthetic (inv.cases.data_class, migration 0007), and simulation output enters only as a
    counterfactual comparison.
  * Cases, members, attachments and the case event log belong to the investigations module (single writer of inv.*):
    this module calls `investigations.api` for access checks, attachments and events and never reads or writes inv.*
    itself. Cases are never deleted: hyp.* rows reference inv.cases with ON DELETE RESTRICT under append-only triggers.
  * Claude never changes an assessment state; the engine runs without the Anthropic key."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints, model_validator

from xray.contracts.analytics import StrictModel
from xray.contracts.dna import Uncertainty
from xray.contracts.investigations import UserRef
from xray.contracts.simulation import ScenarioSpecV1, ShockTarget
from xray.core.schemas import ApiModel, DecimalStr, Provenance

# Terms a property, metric, statistic, label or evidence value may not carry: assessments are never probabilities,
# confidence levels or scores (English, Uzbek Latin and Cyrillic, Russian: ehtimol/эҳтимол, вероятност*, ishonch
# darajasi/ишонч даражаси, ball/балл, kartel/картел*, aybdor/айбдор).
# Matched on word tokens (review N10), so "ballon", "ishonchli", "ishonch oralig‘i", "confidence interval" and z_score
# stay allowed.
FORBIDDEN_TOKENS = frozenset(
    {"ball", "bali", "balli", "ballar", "ballari", "score", "scores", "scoring"}
    | {"балл", "бали", "балли", "баллар", "баллари", "балла", "баллы", "баллов"}
)
FORBIDDEN_PREFIXES = (
    *("probabilit", "likelihood", "guilt", "cartel", "ehtimol", "aybdor", "kartel"),
    *("эҳтимол", "эхтимол", "вероятност", "картел", "айбдор"),
)
QUALIFIED_TERMS = {"ishonch": ("daraja", "bal"), "ишонч": ("дараж", "бал"), "confidence": ("level", "score")}
_WORD = re.compile(r"[0-9a-z\u0400-\u04ff‘’ʻʼ`']+")


def forbidden_term(text: Any) -> bool:
    words = _WORD.findall(str(text).lower())
    for i, word in enumerate(words):
        before = words[i - 1] if i else ""
        after = words[i + 1] if i + 1 < len(words) else ""
        if word in FORBIDDEN_TOKENS and not (word.startswith("scor") and before == "z"):
            return True
        if word.startswith(FORBIDDEN_PREFIXES):
            return True
        if word in QUALIFIED_TERMS and (
            not after or after.startswith(QUALIFIED_TERMS[word])
        ):  # bare, or a level
            return True
    return False


def forbidden_names(names: Any) -> list[str]:
    return sorted(str(n) for n in names if forbidden_term(n))


HYPOTHESES_CONTRACT_VERSION = "hypotheses.v1"
MAX_OBSERVATION_IDS = 500  # per list; the *_count field always gives the full number

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
HypothesisId = Annotated[str, StringConstraints(pattern=r"^H[0-9]{2}$")]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
# exchange:<dataset>, district:<region_id>:<7-digit SOATO>, region:<region_id>:<4-digit SOATO>
MARKET_ID_PATTERN = r"^(exchange:[a-z0-9_]+|district:[a-z_]+:[0-9]{7}|region:[a-z_]+:[0-9]{4})$"
MarketId = Annotated[str, StringConstraints(pattern=MARKET_ID_PATTERN)]

# ------------------------------------------------------------------------------------------------------ events

EventType = Literal[
    "sudden_price_increase",
    "persistent_price_increase",
    "structural_change_point",
    "repeated_parallel_movement",
    "sharp_price_swing",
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
# "signal": any stored signal (ana.signals, surveillance or screening run); the server resolves its engine and maps
# its kind to an event type through registry data (registry/event_types.json). A regional or wholesale-retail
# divergence has no detector yet: an analyst interval may carry that type.
EventOrigin = Literal["signal", "surveillance_episode", "analyst_interval", "simulation_run"]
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
    signal_id: str | None = None  # origin signal (CaseSignalOut.signal_id)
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
    # The area of the case scope (pattern MarketId); without it the normalizer derives it from a single district or
    # region aggregate entity. It names the area an aggregate covers, never a competitive market (decision 22).
    market_id: MarketId | None = None
    note: Annotated[str, StringConstraints(max_length=2000)] | None = None

    @model_validator(mode="after")
    def _reference(self) -> MarketEventSource:
        need = {
            "signal": self.signal_id,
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
    engine: str | None = None  # the producing run's method (surveillance, screening, ...) for a signal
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


class EventSourceFile(ApiModel):
    file_id: str
    name: str
    sha256: Sha256
    retrieved_at: date | None = None  # when the platform retrieved the file (audit; retrospective rule)


class DatasetVersion(ApiModel):
    dataset_id: str
    data_class: Provenance
    snapshot_id: str | None
    source_files: list[EventSourceFile] = Field(default_factory=list)  # only files whose rows were read
    # Known-by-as_of rule of this dataset (meta.dataset_publication): a stated lag, or None (period end).
    publication_lag_days: int | None = None
    publication_basis: str | None = None


class GeographicMarket(ApiModel):
    """Decision 22: a district is not a market. The definition says what the id is and what it is not."""

    market_id: (
        MarketId | None
    )  # e.g. "district:toshkent_shahri:1726290" or "exchange:uzex"; None when undefined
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
    # Responses list at most MAX_OBSERVATION_IDS ids; the full set is stored (hyp.market_event_observations) and
    # its hash is given.
    source_observation_ids: list[str] = Field(default_factory=list, max_length=MAX_OBSERVATION_IDS)
    source_observation_count: int
    source_observation_set_sha256: Sha256  # of the sorted full id list
    data_origin: Provenance
    # Decision 53: labelled demo data (the event's dataset is listed in the snapshot's meta.dataset_demo). Shown with
    # "Namuna ma'lumot"; never real data. Additive: False when the snapshot has no demo table.
    demo: bool = False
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

    @model_validator(mode="after")
    def _no_scores(self) -> AnalyticalTestResult:
        bad = forbidden_names([self.test_id, self.label_uz, *self.statistics])
        if bad:
            raise ValueError(f"forbidden statistic names: {bad}")
        return self


class ComputedMetric(ApiModel):
    name: str
    label_uz: str
    value: float | int | str | bool | None
    unit: str | None = None
    interval: Uncertainty | None = None
    evidence_id: str  # the evidence item (analytical result) the value comes from

    @model_validator(mode="after")
    def _no_scores(self) -> ComputedMetric:
        if forbidden_names([self.name, self.label_uz]):
            raise ValueError(f"forbidden metric name or label: {self.name} / {self.label_uz}")
        return self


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
    # Other hypotheses whose evaluative links reach the same item or a common DERIVED_FROM ancestor of it.
    shared_with: list[HypothesisId] = Field(default_factory=list)
    # The common item or ancestor evidence ids shared with any other link, of this hypothesis or another one.
    dependent_via: list[str] = Field(default_factory=list)
    # Computed from the graph: True exactly when dependent_via is empty. The event's own observation set is not a
    # common root (review N8): statistics read only from the event series count as independent of each other.
    independent: bool

    @model_validator(mode="after")
    def _independence(self) -> EvidenceLink:
        if self.shared_with and not self.dependent_via:
            raise ValueError(
                "a link shared with another hypothesis names the common evidence in dependent_via"
            )
        if self.independent == bool(self.dependent_via):
            raise ValueError(
                "independent is true exactly when the link shares no evidence with any other link"
            )
        return self


class ModelReference(ApiModel):
    kind: Literal[
        "price_explanation", "lag_model", "seasonal_profile", "residual_correlation", "rule", "none"
    ]
    id: str | None  # e.g. the ana.explanation_runs id (GET /price-explanations/{id})
    model_version: str | None
    fit_window: DateRange | None = None
    diagnostics: dict[str, float | int | str | None] = Field(default_factory=dict)


class BenchmarkMember(ApiModel):
    unit_id: str  # competitor unit: "owner:<id>" (verified) or "entity:<id>"
    entity_ids: list[str]
    label: str


class BenchmarkExclusion(ApiModel):
    unit_id: str
    reason_uz: str  # e.g. the event's own unit, same verified owner, other class, too few observations


class BenchmarkDefinition(ApiModel):
    """The comparison set behind a benchmark test (H01 common shock, H08, H09, H11)."""

    rule_uz: str
    members: list[BenchmarkMember]
    excluded: list[BenchmarkExclusion]
    data_class: Provenance
    price_type: str
    freq: ObservationFrequency
    comparability_note_uz: str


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
    benchmark_reference: BenchmarkDefinition | None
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
    # Decision 53: labelled demo data (the event's dataset is listed in the snapshot's meta.dataset_demo). Shown with
    # "Namuna ma'lumot"; never real data. Additive: False when the snapshot has no demo table.
    demo: bool = False
    mode: EvaluationMode
    as_of: date
    snapshot_id: str
    # Directive 07: a result that relied on the period-end fallback or a lower-bound lag, or on a file retrieved after
    # as_of, is a retrospective reconstruction and is labelled so.
    retrospective: bool
    retrospective_reasons_uz: list[str] = Field(default_factory=list)
    execution_timestamp: datetime
    result_sha256: Sha256  # canonical result without ids and timestamps: equal inputs give equal hashes
    reviews: list[EvaluationReviewOut] = Field(default_factory=list)

    @model_validator(mode="after")
    def _two_dimensions(self) -> HypothesisEvaluation:
        check_dimensions(self.evaluation_status, self.evidence_assessment, self.gated_by)
        return self


def check_dimensions(status: str, assessment: str | None, gated_by: list[str]) -> None:
    if (status == "EVALUATED") != (assessment is not None):
        raise ValueError("evidence_assessment is set exactly when evaluation_status is EVALUATED")
    if gated_by and status != "NOT_EVALUATED":
        raise ValueError("a gated hypothesis is NOT_EVALUATED")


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
    # Identical analytical inputs give the same key: one item per key in a run.
    shared_key: str
    # DERIVED_FROM ancestors (evidence ids): the model run, signal or driver series this item was computed from.
    derived_from: list[str] = Field(default_factory=list)
    used_by: list[HypothesisId]  # hypotheses whose evaluation links to this item
    open_ref: OpenRef
    content_sha256: Sha256
    created_by: UserRef | None = None
    created_at: datetime | None = None

    @model_validator(mode="after")
    def _coupled(self) -> EvidenceItem:
        check_epistemic(self.kind, self.epistemic_type, self.data_class)
        bad = forbidden_names([*self.values, self.title_uz])
        if bad:
            raise ValueError(f"forbidden value names: {bad}")
        return self


_OBSERVED_KINDS = {"source_observations", "quality_check", "analyst_record"}
_ESTIMATE_KINDS = {"analytic_result", "model_estimate"}
_OBSERVED_CLASSES = {
    Provenance.observed_public,
    Provenance.observed_authorized,
    Provenance.aggregated_observations,
}


def check_epistemic(kind: str, epistemic: str, data_class: Provenance) -> None:
    """Kind, epistemic type and data class agree: simulation only as simulation_output, synthetic data only as
    synthetic_evaluation, an assumption never labelled observed, an estimate never labelled an observation."""
    cls = Provenance(data_class)
    if kind == "assumption" and epistemic != "assumption":
        raise ValueError("an assumption is epistemic type assumption")
    if kind == "simulation_comparison" and (epistemic != "simulation" or cls != Provenance.simulation_output):
        raise ValueError("a simulation comparison is simulation / simulation_output")
    if (epistemic == "simulation") != (cls == Provenance.simulation_output and kind != "assumption"):
        raise ValueError("epistemic type simulation exactly for simulation_output")
    if cls == Provenance.synthetic_evaluation and epistemic not in ("synthetic_evaluation", "assumption"):
        raise ValueError("synthetic data is epistemic type synthetic_evaluation")
    if epistemic == "synthetic_evaluation" and cls != Provenance.synthetic_evaluation:
        raise ValueError("epistemic type synthetic_evaluation only for synthetic_evaluation data")
    if epistemic == "observed" and kind not in _OBSERVED_KINDS:
        raise ValueError(f"{kind} is never an observation")
    if epistemic == "model_estimate" and kind not in _ESTIMATE_KINDS:
        raise ValueError(f"{kind} is not a model estimate")
    if epistemic == "observed" and cls not in _OBSERVED_CLASSES:
        raise ValueError(
            f"an observation is observed_public, observed_authorized or aggregated_observations, not {cls}"
        )
    if epistemic == "model_estimate" and cls != Provenance.estimated_parameters:
        raise ValueError(f"a model estimate over real data is estimated_parameters, not {cls}")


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


class EvidenceGraphNode(ApiModel):
    ref: NodeRef
    label_uz: str
    status: str | None = None  # evaluation status, test outcome, request review status
    data_class: Provenance | None = None


class SharedEvidence(ApiModel):
    evidence_id: str  # the shared item or the common ancestor
    hypothesis_ids: list[HypothesisId]
    linked_evidence_ids: list[str]  # the items through which those hypotheses depend on it
    note_uz: str  # "bitta manba: mustaqil tasdiq sifatida qayta sanalmaydi"


class EvidenceGraph(ApiModel):
    case_id: str
    run_id: str
    event_id: str
    nodes: list[EvidenceGraphNode]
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
    """One request as the given run derived it (an append-only per-run snapshot: rank, reason, availability), with
    the request's current review status and history (the only mutable part)."""

    request_id: str
    request_key: str  # stable across runs: event + template; a recalculation keeps the review history
    case_id: str
    run_id: str  # the run whose snapshot this is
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


class AnalystEvidenceCreate(StrictModel):
    """An authorized record. It never changes an earlier run; it enters the next run of the hypotheses it names.

    The document is case evidence created by POST /cases/{id}/attachments (investigations computes its sha256 on the
    server); the record references it. Records are checked against the event: entity of the event's dataset,
    product key of the event's product, period overlapping [baseline start, as-of] (422 invalid_evidence_record)."""

    event_id: str
    title: ShortText
    data_class: Provenance  # must be in the case's class family (422 mixed_data_class)
    hypothesis_ids: list[HypothesisId] = Field(min_length=1, max_length=14)
    request_id: str | None = None  # the evidence request it answers
    attachment_evidence_id: str | None = None  # inv evidence id of the uploaded document
    records: list[AnalystRecord] = Field(default_factory=list, max_length=500)
    # The submitting analyst states the record was checked against its document; the server stores who and when.
    # Unverified records are context only and never move an assessment.
    verified: bool
    supersedes: str | None = None  # an earlier record of this case it replaces (that one becomes superseded)
    note: Annotated[str, StringConstraints(max_length=4000)] | None = None

    @model_validator(mode="after")
    def _content(self) -> AnalystEvidenceCreate:
        if not self.records and self.attachment_evidence_id is None:
            raise ValueError("a record needs structured rows or an attachment")
        return self


class AnalystEvidenceWithdraw(StrictModel):
    reason: Text


class AnalystEvidenceOut(ApiModel):
    record_id: str
    case_id: str
    event_id: str
    title: str
    data_class: Provenance
    hypothesis_ids: list[HypothesisId]
    request_id: str | None
    attachment_evidence_id: str | None
    document_sha256: Sha256 | None  # from the case evidence, computed by the server
    records: list[AnalystRecord]
    verified: bool
    verified_by: UserRef | None
    verified_at: datetime | None
    status: Literal["active", "superseded", "withdrawn"]
    supersedes: str | None
    superseded_by: str | None
    withdrawn_reason: str | None
    content_sha256: Sha256
    note: str | None
    created_by: UserRef
    created_at: datetime


# ------------------------------------------------------------------------------------------------------ runs


class EvaluateRequest(StrictModel):
    event_id: str
    hypothesis_ids: list[HypothesisId] = Field(default_factory=list, max_length=14)  # empty: every active one
    # Default: available_from of the event's last observation; an earlier date is 422 invalid_as_of (the event
    # itself would not be known by then).
    as_of: date | None = None
    snapshot_id: str | None = (
        None  # default: the event's snapshot; any ready or retired snapshot can be pinned
    )
    background: bool = False


class RecalculateRequest(StrictModel):
    run_id: str
    # Empty: the hypotheses affected by records added or withdrawn since the run.
    hypothesis_ids: list[HypothesisId] = Field(default_factory=list, max_length=14)
    snapshot: Literal["parent", "current"] = (
        "parent"  # "current": an explicit, recorded move to a newer snapshot
    )
    # "parent": the versions the earlier runs used (pinned); "current": an explicit move to the registry's active
    # versions (trigger registry_update; with no hypothesis_ids, the hypotheses whose version changed).
    registry: Literal["parent", "current"] = "parent"
    reason: Text


RunTrigger = Literal["initial", "recalculate", "evidence_update", "snapshot_update", "registry_update"]


class HypothesisRunSummary(ApiModel):
    run_id: str
    case_id: str
    event_id: str
    parent_run_id: str | None
    trigger: RunTrigger
    mode: EvaluationMode
    demo: bool = False  # the event's demo flag (decision 53)
    snapshot_id: str
    as_of: date
    # Directive 07: a result that relied on the period-end fallback or a lower-bound lag, or on a file retrieved after
    # as_of, is a retrospective reconstruction and is labelled so.
    retrospective: bool
    retrospective_reasons_uz: list[str] = Field(default_factory=list)
    source_dataset_versions: list[DatasetVersion]  # every file read, with its sha256 and retrieval date
    registry_versions: dict[str, str]  # hypothesis id -> version used
    methodology_version: str
    code_version: str  # the server build that ran it
    method_versions: dict[str, str]  # evaluator and reused-service versions (explanation, residual, ...)
    analyst_evidence_ids: list[str]  # the records that entered this run
    # hypothesis id -> the evaluation id of the unchanged result this run reuses
    inherited_from: dict[str, str] = Field(default_factory=dict)
    # Inserted on completion: "partial" when an evaluator failed (that hypothesis is FAILED, the rest stand).
    status: Literal["succeeded", "partial"]
    # Dependency-aware invalidation: a newer registry or method version, or a record added or withdrawn since, affects
    # it. A newer snapshot alone is not staleness (runs are pinned); it is listed as information.
    stale: bool
    stale_reasons_uz: list[str]
    created_by: UserRef | None
    created_at: datetime


class HypothesisRunOut(HypothesisRunSummary):
    evaluations: list[HypothesisEvaluation]


class HypothesisMatrixRow(ApiModel):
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
    demo: bool = False  # the evaluation's demo flag
    retrospective: bool

    @model_validator(mode="after")
    def _two_dimensions(self) -> HypothesisMatrixRow:
        check_dimensions(self.evaluation_status, self.evidence_assessment, self.gated_by)
        return self


class HypothesisMatrix(ApiModel):
    case_id: str
    event: MarketEvent
    run: HypothesisRunSummary | None  # None: never evaluated
    rows: list[HypothesisMatrixRow]  # registry order (H01..H14)
    note_uz: str  # "Baholash — tahlil uchun yo‘nalish; huquqbuzarlik xulosasi emas. Ehtimollik berilmaydi."


# ------------------------------------------------------------------------------------------------------ region 2


class SeriesPoint(ApiModel):
    date: date
    value: float
    observation_id: str | None  # opens /sources/lineage; None for a computed point


FactorClass = Literal["external", "internal", "competition"]


class FactorPoint(ApiModel):
    date: date
    factor: str  # usd_uzs | wholesale_price | ...
    label_uz: str  # the explanation engine's label
    factor_class: FactorClass
    value: float
    unit: str
    dataset_id: str
    data_class: Provenance


class ExpectedMovement(ApiModel):
    """Event-level expected change from the base to the end date (the explanation run's model)."""

    base_date: date
    end_date: date
    observed_change_pct: float  # the explanation run's observed change over base_date -> end_date
    expected_change_pct: float
    interval: Uncertainty  # prediction interval in percent at `level`
    residual_change_pct: float
    residual_z: float | None
    model: ModelReference


class ExpectedPathPoint(ApiModel):
    """One grid period of the explanation run's own path (ExplanationOut.path), cumulative from the base period and
    converted to price with the run's base_price: price = base_price * exp(log). The last point reproduces the
    event-level decomposition. Only periods the engine published are returned; nothing is interpolated. A period
    whose expected values are null (no valid decomposition) is left out."""

    date: date  # the grid period (week start, month start or day)
    observed: float | None  # None for a period without an observation (never filled)
    expected: float
    expected_low: float  # 95 % prediction band of the expected path
    expected_high: float
    n_obs: int


class EventMarker(ApiModel):
    date: date
    kind: Literal["baseline", "start", "end", "signal", "as_of"]
    label_uz: str


class ResidualPoint(ApiModel):
    """Observed against expected on one published period of the expected path, in percent of the expected price:
    residual_pct = 100 * (observed / expected - 1). The band is the path's 95 % band in the same terms, so a point
    inside it moved as the drivers predict. A period without an observation is left out: a gap, never filled. Draw it
    as a baseline series around 0."""

    date: date
    residual_pct: float
    band_low_pct: float  # 100 * (expected_low / expected - 1)
    band_high_pct: float  # 100 * (expected_high / expected - 1)


class ChartRegion(ApiModel):
    """A dated window drawn behind the price (PriceChart's region primitive). baseline and event are the event's own
    windows. Evidence measured over the baseline is listed on the baseline region. Evidence measured over the event
    window, or from the baseline to the event's end, is listed on the event region. Evidence over any other period
    gets a region of its own, one per period and data class. The event's own observation set is never a region:
    the observed series shows it."""

    start: date
    end: date  # inclusive
    kind: Literal["baseline", "event", "evidence"]
    label_uz: str
    evidence_ids: list[str] = Field(default_factory=list)  # items of the run's evidence graph
    used_by: list[HypothesisId] = Field(default_factory=list)  # the hypotheses that used those items
    data_class: Provenance
    source: EventOriginRef | None = None  # the event region only: where the event came from


class QualityFindingRef(ApiModel):
    rule_id: str
    title_uz: str | None  # the rule's title (meta.quality_rules); None when the rule is not listed
    classification: str | None  # A to E, as in meta.quality_rules
    decision: str | None  # the reviewer's decision in data's record-decision queue; None: not reviewed
    resulting_state: str  # the record's reliability state after the decisions


class QualityMarker(ApiModel):
    """An observation in the shown window that data quality excluded, limited or reviewed (PriceChart's
    data-quality marker). It is placed by date only: an excluded price may be an artefact, so it is never drawn as a
    price. States and decisions are the snapshot's, so the reviewer's decisions are those built into it."""

    date: date
    observation_id: str  # opens /sources/lineage
    entity_id: str
    reliability_state: str  # accepted | accepted_with_limitations | quarantined | rejected
    excluded: bool  # not eligible: never in the series, the event or any statistic
    label_uz: str  # one line: the state and the first rule's title
    findings: list[QualityFindingRef]  # empty when the state alone explains it


class ObservedExpected(ApiModel):
    """Dates: an observation's `date` (observed, quality_markers) is its stored obs_date, which the warehouse contract
    makes the period's first day (week: its first day, an ISO Monday in our weekly data; month: the 1st; day: the
    day). expected_path and residual_path dates are the explanation grid's period starts (ISO Monday weeks, 1st of the
    month, the day), so they line up with observations dated at period starts. event_markers and regions are calendar
    dates, inclusive, as the event defines them (a weekly window Monday to Sunday holds the observation dated that
    Monday). A replay frame cuts at observation dates, so a frame on a recorded date shows that observation."""

    case_id: str
    event_id: str
    run_id: str | None
    price_type: str
    unit: str
    freq: ObservationFrequency
    data_class: Provenance
    observed: list[SeriesPoint]
    event_markers: list[EventMarker]
    expected: ExpectedMovement | None
    expected_unavailable_reason_uz: str | None  # set exactly when expected is None
    # Additive (DNA ExplanationOut.path): empty for runs stored before the path existed or without an explanation.
    expected_path: list[ExpectedPathPoint] = Field(default_factory=list)
    factor_timeline: list[FactorPoint]
    # Additive (directive 11, PriceChart primitives): what the chart states (source, period, cut), the residuals, the
    # dated regions and the data-quality markers. as_of is the run's as-of, else the event's available_from; without
    # a frame everything shown is what was available by then. With a frame (?frame=, a replay), everything shown is
    # cut at observations dated on or before it instead, and the run is the one with the latest as-of on or before it.
    # The service always sets dataset_id, period and as_of; they default to None only for clients typed before them.
    dataset_id: str | None = None  # the shown series' source dataset
    period: DateRange | None = None  # the window shown: from CONTEXT_PERIODS before the baseline to the end
    as_of: date | None = None
    frame: date | None = None  # the replay frame asked for
    residual_path: list[ResidualPoint] = Field(default_factory=list)  # from expected_path
    regions: list[ChartRegion] = Field(default_factory=list)  # baseline, event, then evidence by start
    # At most 500, keeping excluded markers first, then limited, then reviewed; returned by date.
    quality_markers: list[QualityMarker] = Field(default_factory=list)
    quality_markers_total: int = 0  # every marker in the window, before the cap


# ------------------------------------------------------------------------------------------------------ counterfactual


class AssumptionOut(ApiModel):
    path: str  # dotted path in the scenario spec, e.g. "shocks[0].value"
    value: float | int | str | None
    source: Literal["observed", "estimated", "assumption"]
    evidence_id: str | None
    note_uz: str


class CounterfactualSpec(ApiModel):
    spec_id: str  # stored (hyp.counterfactual_specs); compare accepts runs whose stored spec matches a spec of the event
    evaluation_id: str
    hypothesis_id: HypothesisId
    mechanism: ShockTarget
    spec: ScenarioSpecV1  # editable shock values; validated by POST /simulation/scenarios/{id}/validate
    spec_sha256: Sha256
    assumptions: list[AssumptionOut]
    identification_note_uz: str  # reproduction shows plausibility under assumptions, never the actual cause
    data_class: Literal["simulation_output"] = "simulation_output"


class CounterfactualCompareRequest(StrictModel):
    """Simulation run ids only: the server loads each run's paths and stored spec from the simulation service. A run
    belongs when its spec equals a spec issued for this event except for shock values, and its shock targets are
    issued mechanisms (a baseline run has none); otherwise 422 counterfactual_spec_mismatch."""

    run_ids: list[str] = Field(min_length=1, max_length=12)
    product_key: str | None = None  # the event's product only (the default); another is unknown_product_key
    tolerance_pp: float = Field(default=1.0, gt=0, le=50)  # paths closer than this are not distinguishable


class SimulatedPath(ApiModel):
    mechanism: str  # the run's shock targets joined by "+", or "baseline"
    run_id: str  # simulation run (class simulation_output)
    scenario_id: str
    role: Literal["baseline", "scenario"]
    spec_sha256: Sha256
    artifact_sha256: str | None
    points: list[tuple[int, float]]  # (day, cumulative % change from day 0), loaded from the stored artefact
    low: list[float] | None = None  # replicate band (simulation range, not a prediction interval)
    high: list[float] | None = None
    interval_label: str | None = None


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
    base_date: date  # day 0 of every path: the event's baseline observation (the issued spec's start_date)
    # (day, cumulative % change from day 0): the event's own observations, median across sellers per date. The
    # event's data class, never simulated; fits leave day 0 out (0 against 0 by construction).
    observed: list[tuple[int, float]]
    spec_ids: list[str]
    paths: list[SimulatedPath]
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
    matrix: list[HypothesisMatrixRow]
    evidence: list[EvidenceItem]
    shared_evidence: list[SharedEvidence]
    evidence_requests: list[EvidenceRequest]
    data_classes: list[Provenance]
    limitations_uz: list[str]
    disclaimer_uz: str  # signals are leads, not findings; no probabilities; not a state service
    generated_at: datetime


HypothesisEvaluation.model_rebuild()
