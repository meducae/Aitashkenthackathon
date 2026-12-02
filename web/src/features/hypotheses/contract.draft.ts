/*
 * Types of the hypotheses contract (server/src/xray/contracts/hypotheses.py, merged on platform/v1 at 33a3fb8; the
 * generated output is identical to revision 04b4275), generated with the gen:api tool chain (Pydantic JSON Schema ->
 * json-schema-to-typescript). Not hand-written. Replaced by src/api/generated once cli.py exports these models.
 */

/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
export type Provenance =
  | "observed_public"
  | "observed_authorized"
  | "aggregated_observations"
  | "estimated_parameters"
  | "synthetic_evaluation"
  | "simulation_output";

export interface MarketEvent {
  event_id: string;
  contract_version?: string;
  case_id: string | null;
  event_type:
    | "sudden_price_increase"
    | "persistent_price_increase"
    | "structural_change_point"
    | "repeated_parallel_movement"
    | "sharp_price_swing"
    | "abnormal_benchmark_deviation"
    | "offered_supply_reduction"
    | "unusual_auction_premium"
    | "regional_price_divergence"
    | "wholesale_retail_divergence"
    | "unusual_price_decrease"
    | "data_integrity_anomaly"
    | "analyst_interval"
    | "simulated_scenario";
  source: EventOriginRef;
  mode: "observed" | "synthetic_evaluation" | "simulation";
  product_id: string;
  product_key: string;
  product_label: string;
  product_specification: {
    [k: string]: unknown;
  };
  regulatory_entries: RegistryEntryRef[];
  market_type: "exchange" | "wholesale" | "retail";
  price_type: string;
  price_class: "transaction" | "quotation" | "initial_auction" | "range_bound" | "retail" | "aggregate" | "simulated";
  currency: string;
  unit: string;
  price_unit_label: string;
  enterprise_ids: string[];
  enterprise_labels: string[];
  independent_owner_ids: string[];
  owner_verification: "verified" | "partly_verified" | "not_verified" | "aggregate";
  geographic_market: GeographicMarket;
  observation_start: string;
  observation_end: string;
  duration_days: number;
  baseline_period: BaselinePeriod;
  observation_frequency: "day" | "week" | "month";
  price_before: string;
  price_after: string;
  absolute_change: string;
  percentage_change: number;
  source_dataset_ids: string[];
  source_dataset_versions: DatasetVersion[];
  /**
   * @maxItems 500
   */
  source_observation_ids?: string[];
  source_observation_count: number;
  source_observation_set_sha256: string;
  data_origin: Provenance;
  data_quality_status: "passed" | "passed_with_limitations" | "failed" | "not_checked";
  data_quality_notes: string[];
  observation_coverage: ObservationCoverage;
  detector_version: string | null;
  detection_configuration: {
    [k: string]: unknown;
  };
  snapshot_id: string;
  note?: string | null;
  created_by?: UserRef | null;
  created_at?: string | null;
}
export interface EventOriginRef {
  origin: "signal" | "surveillance_episode" | "analyst_interval" | "simulation_run";
  engine?: string | null;
  signal_id?: string | null;
  signal_key?: string | null;
  episode_id?: string | null;
  episode_key?: string | null;
  screening_run_id?: string | null;
  simulation_run_id?: string | null;
  rule_version?: string | null;
}
/**
 * The regulatory registry position the product belongs to (obs.monitored_products), with its legal source.
 */
export interface RegistryEntryRef {
  registry_id: string;
  entry_id: string;
  position: string;
  official_name: string;
  entry_status: string;
  document_version_id: string;
}
/**
 * Decision 22: a district is not a market. The definition says what the id is and what it is not.
 */
export interface GeographicMarket {
  market_id: string | null;
  region_id: string | null;
  district: string | null;
  definition_uz: string;
}
export interface BaselinePeriod {
  start: string;
  end: string;
  definition_uz: string;
}
export interface DatasetVersion {
  dataset_id: string;
  data_class: Provenance;
  snapshot_id: string | null;
  source_files?: SourceFileRef[];
  publication_lag_days?: number | null;
  publication_basis?: string | null;
}
export interface SourceFileRef {
  file_id: string;
  name: string;
  sha256: string;
  retrieved_at?: string | null;
}
export interface ObservationCoverage {
  observed: number;
  expected: number | null;
  missing: number | null;
  calendar_id: string | null;
  calendar_basis: string | null;
  gaps?: DateRange[];
}
export interface DateRange {
  start: string;
  end: string;
}
export interface UserRef {
  id: string;
  username: string;
  display_name: string;
}

/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
export interface HypothesisMatrix {
  case_id: string;
  event: MarketEvent;
  run: HypothesisRunSummary | null;
  rows: MatrixRow[];
  note_uz: string;
}
/**
 * The regulatory registry position the product belongs to (obs.monitored_products), with its legal source.
 */
/**
 * Decision 22: a district is not a market. The definition says what the id is and what it is not.
 */
export interface HypothesisRunSummary {
  run_id: string;
  case_id: string;
  event_id: string;
  parent_run_id: string | null;
  trigger: "initial" | "recalculate" | "evidence_update" | "snapshot_update" | "registry_update";
  mode: "observed" | "synthetic_evaluation" | "simulation";
  snapshot_id: string;
  as_of: string;
  retrospective: boolean;
  retrospective_reasons_uz?: string[];
  source_dataset_versions: DatasetVersion[];
  registry_versions: {
    [k: string]: string;
  };
  methodology_version: string;
  code_version: string;
  method_versions: {
    [k: string]: string;
  };
  analyst_evidence_ids: string[];
  inherited_from?: {
    [k: string]: string;
  };
  status: "succeeded" | "partial";
  stale: boolean;
  stale_reasons_uz: string[];
  created_by: UserRef | null;
  created_at: string;
}
export interface MatrixRow {
  evaluation_id: string;
  hypothesis_id: string;
  hypothesis_version: string;
  title_uz: string;
  mechanism_uz: string;
  family: string;
  evaluation_status: "NOT_APPLICABLE" | "NOT_EVALUATED" | "INSUFFICIENT_DATA" | "EVALUATED" | "FAILED";
  evidence_assessment:
    | (
        | "SUPPORTING_EVIDENCE"
        | "CONSISTENT_WITH_AVAILABLE_DATA"
        | "MIXED_EVIDENCE"
        | "CONTRADICTING_EVIDENCE"
        | "INCONCLUSIVE"
      )
    | null;
  status_reason_uz: string;
  supporting_evidence_ids: string[];
  contradicting_evidence_ids: string[];
  shared_evidence_ids: string[];
  missing_data: DataRequirementState[];
  method_id: string;
  method_version: string;
  competing_hypothesis_ids: string[];
  gated_by: string[];
  next_request_id: string | null;
  data_origin: Provenance;
  retrospective: boolean;
}
export interface DataRequirementState {
  requirement_id: string;
  label_uz: string;
  met: boolean;
  detail_uz: string;
  availability:
    | "available_in_snapshot"
    | "public_source_not_ingested"
    | "requires_authorization"
    | "analyst_can_provide"
    | "not_in_platform";
}

/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
export interface HypothesisEvaluation {
  evaluation_id: string;
  run_id: string;
  investigation_id: string;
  event_id: string;
  hypothesis_id: string;
  hypothesis_version: string;
  methodology_version: string;
  contract_version?: string;
  title_uz: string;
  mechanism_uz: string;
  evaluation_status: "NOT_APPLICABLE" | "NOT_EVALUATED" | "INSUFFICIENT_DATA" | "EVALUATED" | "FAILED";
  evidence_assessment:
    | (
        | "SUPPORTING_EVIDENCE"
        | "CONSISTENT_WITH_AVAILABLE_DATA"
        | "MIXED_EVIDENCE"
        | "CONTRADICTING_EVIDENCE"
        | "INCONCLUSIVE"
      )
    | null;
  status_reason_uz: string;
  method_id: string;
  method_version: string;
  applicability_reason_uz: string;
  gated_by?: string[];
  required_data: DataRequirementState[];
  available_data: string[];
  missing_data: string[];
  supporting_evidence: EvidenceLink[];
  contradicting_evidence: EvidenceLink[];
  consistent_evidence: EvidenceLink[];
  unresolved_evidence: EvidenceLink[];
  tests: AnalyticalTestResult[];
  computed_metrics: ComputedMetric[];
  benchmark_reference: BenchmarkDefinition | null;
  model_reference: ModelReference | null;
  uncertainty: UncertaintyItem[];
  observation_coverage: ObservationCoverage | null;
  confounding_factors_uz: string[];
  competing_hypothesis_ids: string[];
  limitations_uz: string[];
  recommended_evidence_requests: string[];
  recommended_analytical_actions: AnalyticalAction[];
  /**
   * @maxItems 500
   */
  source_observation_ids?: string[];
  source_observation_count: number;
  source_dataset_versions: DatasetVersion[];
  data_origin: Provenance;
  mode: "observed" | "synthetic_evaluation" | "simulation";
  as_of: string;
  snapshot_id: string;
  retrospective: boolean;
  retrospective_reasons_uz?: string[];
  execution_timestamp: string;
  result_sha256: string;
  reviews?: EvaluationReviewOut[];
}
export interface EvidenceLink {
  evidence_id: string;
  relationship:
    | "SUPPORTS"
    | "CONTRADICTS"
    | "CONSISTENT_WITH"
    | "REQUIRES"
    | "DEPENDS_ON"
    | "ALTERNATIVE_TO"
    | "DERIVED_FROM"
    | "UNRESOLVED";
  shared_with?: string[];
  dependent_via?: string[];
  independent: boolean;
}
export interface AnalyticalTestResult {
  test_id: string;
  label_uz: string;
  method_id: string;
  method_version: string;
  outcome: "supports" | "consistent" | "contradicts" | "inconclusive" | "not_run";
  statistics: {
    [k: string]: number | string | boolean | null;
  };
  reason_uz: string;
  evidence_ids: string[];
}
export interface ComputedMetric {
  name: string;
  label_uz: string;
  value: number | string | boolean | null;
  unit?: string | null;
  interval?: Uncertainty | null;
  evidence_id: string;
}
export interface Uncertainty {
  se?: number | null;
  ci_low?: number | null;
  ci_high?: number | null;
  level?: number | null;
  method?: string | null;
}
/**
 * The comparison set behind a benchmark test (H01 common shock, H08, H09, H11).
 */
export interface BenchmarkDefinition {
  rule_uz: string;
  members: BenchmarkMember[];
  excluded: BenchmarkExclusion[];
  data_class: Provenance;
  price_type: string;
  freq: "day" | "week" | "month";
  comparability_note_uz: string;
}
export interface BenchmarkMember {
  unit_id: string;
  entity_ids: string[];
  label: string;
}
export interface BenchmarkExclusion {
  unit_id: string;
  reason_uz: string;
}
export interface ModelReference {
  kind: "price_explanation" | "lag_model" | "seasonal_profile" | "residual_correlation" | "rule" | "none";
  id: string | null;
  model_version: string | null;
  fit_window?: DateRange | null;
  diagnostics?: {
    [k: string]: number | string | null;
  };
}
export interface UncertaintyItem {
  kind:
    | "prediction_interval"
    | "parameter_interval"
    | "sensitivity_range"
    | "model_disagreement"
    | "data_coverage"
    | "unidentified_factor"
    | "simulation_range";
  label_uz: string;
  low?: number | null;
  high?: number | null;
  level?: number | null;
  unit?: string | null;
  note_uz?: string | null;
  evidence_id?: string | null;
}
export interface AnalyticalAction {
  action_id: string;
  label_uz: string;
  reason_uz: string;
  hypothesis_ids: string[];
  parameters?: {
    [k: string]: unknown;
  };
}
export interface EvaluationReviewOut {
  id: string;
  kind: string;
  note: string;
  created_by: UserRef;
  created_at: string;
}
/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
export interface EvidenceGraph {
  case_id: string;
  run_id: string;
  event_id: string;
  nodes: GraphNode[];
  relationships: EvidenceRelationship[];
  evidence: EvidenceItem[];
  shared_evidence: SharedEvidence[];
}
export interface GraphNode {
  ref: NodeRef;
  label_uz: string;
  status?: string | null;
  data_class?: Provenance | null;
}
export interface NodeRef {
  node_type:
    "market_event" | "hypothesis" | "analytical_test" | "evidence" | "source_observation" | "investigation_action";
  node_id: string;
}
export interface EvidenceRelationship {
  relationship_id: string;
  run_id: string;
  source: NodeRef;
  target: NodeRef;
  relationship:
    | "SUPPORTS"
    | "CONTRADICTS"
    | "CONSISTENT_WITH"
    | "REQUIRES"
    | "DEPENDS_ON"
    | "ALTERNATIVE_TO"
    | "DERIVED_FROM"
    | "UNRESOLVED";
  hypothesis_id: string | null;
  note_uz?: string | null;
}
export interface EvidenceItem {
  evidence_id: string;
  run_id: string | null;
  case_id: string;
  kind:
    | "source_observations"
    | "analytic_result"
    | "model_estimate"
    | "quality_check"
    | "analyst_record"
    | "assumption"
    | "simulation_comparison";
  epistemic_type: "observed" | "model_estimate" | "assumption" | "synthetic_evaluation" | "simulation";
  data_class: Provenance;
  title_uz: string;
  values: {
    [k: string]: number | string | boolean | null;
  };
  units?: {
    [k: string]: string;
  };
  dataset_id: string | null;
  dataset_version: DatasetVersion | null;
  /**
   * @maxItems 500
   */
  observation_ids?: string[];
  observation_count?: number;
  observation_period: DateRange | null;
  method_id: string | null;
  method_version: string | null;
  model_version: string | null;
  parameters?: {
    [k: string]: unknown;
  };
  limitations_uz?: string[];
  shared_key: string;
  derived_from?: string[];
  used_by: string[];
  open_ref: OpenRef;
  content_sha256: string;
  created_by?: UserRef | null;
  created_at?: string | null;
}
/**
 * How the workspace opens the original: lineage of observations, a stored analysis or a case record.
 */
export interface OpenRef {
  kind:
    | "lineage"
    | "price_explanation"
    | "dna_profile"
    | "signal"
    | "episode"
    | "case_evidence"
    | "simulation_run"
    | "none";
  id?: string | null;
  dataset_id?: string | null;
  /**
   * @maxItems 500
   */
  observation_ids?: string[];
}
export interface SharedEvidence {
  evidence_id: string;
  hypothesis_ids: string[];
  linked_evidence_ids: string[];
  note_uz: string;
}

/**
 * One request as the given run derived it (an append-only per-run snapshot: rank, reason, availability), with
 * the request's current review status and history (the only mutable part).
 */
export interface EvidenceRequest {
  request_id: string;
  request_key: string;
  case_id: string;
  run_id: string;
  event_id: string;
  template_id: string;
  requested_evidence_uz: string;
  reason_uz: string;
  hypothesis_ids: string[];
  requirement_id: string;
  test_id: string | null;
  expected_value_uz: string;
  distinguishes: string[];
  required_period: DateRange;
  required_product_specification: {
    [k: string]: unknown;
  };
  relevant_enterprise_ids: string[];
  current_availability:
    | "available_in_snapshot"
    | "public_source_not_ingested"
    | "requires_authorization"
    | "analyst_can_provide"
    | "not_in_platform";
  review_status: "proposed" | "requested" | "received" | "under_review" | "accepted" | "rejected" | "not_needed";
  priority_rank: number;
  priority_reason_uz: string;
  priority_components: {
    [k: string]: number;
  };
  history: RequestEventOut[];
  created_at: string;
  updated_at: string;
}
export interface RequestEventOut {
  at: string;
  actor: UserRef | null;
  from_status: ("proposed" | "requested" | "received" | "under_review" | "accepted" | "rejected" | "not_needed") | null;
  to_status: "proposed" | "requested" | "received" | "under_review" | "accepted" | "rejected" | "not_needed";
  note: string | null;
  evidence_id: string | null;
}
export interface RecommendedActions {
  case_id: string;
  run_id: string;
  evidence_requests: EvidenceRequest[];
  analytical_actions: AnalyticalAction[];
  note_uz: string;
}
/**
 * One request as the given run derived it (an append-only per-run snapshot: rank, reason, availability), with
 * the request's current review status and history (the only mutable part).
 */
/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
export interface ObservedExpected {
  case_id: string;
  event_id: string;
  run_id: string | null;
  price_type: string;
  unit: string;
  freq: "day" | "week" | "month";
  data_class: Provenance;
  observed: SeriesPoint[];
  event_markers: EventMarker[];
  expected: ExpectedMovement | null;
  expected_unavailable_reason_uz: string | null;
  factor_timeline: FactorPoint[];
}
export interface SeriesPoint {
  date: string;
  value: number;
  observation_id: string | null;
}
export interface EventMarker {
  date: string;
  kind: "baseline" | "start" | "end" | "signal" | "as_of";
  label_uz: string;
}
/**
 * Event-level expected change from the base to the end date (the explanation run's model). A per-date
 * expected path is not published by the explanation engine yet; the workspace never draws one it was not given.
 */
export interface ExpectedMovement {
  base_date: string;
  end_date: string;
  observed_change_pct: number;
  expected_change_pct: number;
  interval: Uncertainty;
  residual_change_pct: number;
  residual_z: number | null;
  model: ModelReference;
}
export interface FactorPoint {
  date: string;
  factor: string;
  label_uz: string;
  factor_class: "external" | "internal" | "competition";
  value: number;
  unit: string;
  dataset_id: string;
  data_class: Provenance;
}

export interface CounterfactualSpec {
  spec_id: string;
  evaluation_id: string;
  hypothesis_id: string;
  mechanism:
    | "usd_uzs"
    | "inflation"
    | "wholesale_price"
    | "offered_supply"
    | "import_cost"
    | "fuel_transport"
    | "tax_tariff"
    | "seasonal_demand"
    | "local_demand"
    | "competitor_entry"
    | "competitor_exit"
    | "pricing_behavior";
  spec: ScenarioSpecV1;
  spec_sha256: string;
  assumptions: AssumptionOut[];
  identification_note_uz: string;
  data_class?: "simulation_output";
}
export interface ScenarioSpecV1 {
  spec_version?: "scenario.v1";
  name: string;
  /**
   * @minItems 1
   * @maxItems 30
   */
  products: [string, ...string[]];
  /**
   * @maxItems 14
   */
  regions?: string[];
  start_date: string;
  horizon_days: number;
  parameter_set_id?: string | null;
  population: PopulationSpec;
  demand?: DemandSpec;
  pricing?: PricingSpec;
  /**
   * @maxItems 50
   */
  shocks?: ShockSpec[];
  /**
   * @maxItems 10
   */
  coordination_tests?: CoordinationTest[];
  seed?: number;
  replicates?: number;
}
export interface PopulationSpec {
  owners: number;
  /**
   * @minItems 1
   * @maxItems 20
   */
  branches_per_owner?: [number, ...number[]];
  /**
   * @maxItems 14
   */
  regions?: string[];
  strategy_mix?: {
    [k: string]: number;
  };
}
export interface DemandSpec {
  model?: "constant_elasticity" | "logit";
  elasticity?: number;
  elasticity_ref?: string | null;
}
export interface PricingSpec {
  rule?: "partial_adjustment";
  adjustment_speed?: number;
  menu_cost_threshold_pct?: number;
  asymmetry?: number;
  markup?: number;
}
export interface ShockSpec {
  target:
    | "usd_uzs"
    | "inflation"
    | "wholesale_price"
    | "offered_supply"
    | "import_cost"
    | "fuel_transport"
    | "tax_tariff"
    | "seasonal_demand"
    | "local_demand"
    | "competitor_entry"
    | "competitor_exit"
    | "pricing_behavior";
  unit: "percent_change" | "percentage_points" | "absolute" | "count" | "trajectory";
  value?: number | null;
  /**
   * @maxItems 1000
   */
  trajectory?: TrajectoryPoint[];
  start_day: number;
  end_day?: number | null;
  /**
   * @maxItems 30
   */
  product_keys?: string[];
  /**
   * @maxItems 14
   */
  regions?: string[];
  channel?: ("costs" | "demand" | "wholesale" | "fx_pass_through" | "supply" | "structure" | "behavior") | null;
  note?: string | null;
}
export interface TrajectoryPoint {
  day: number;
  value: number;
}
/**
 * Synthetic coordinated pricing for detector validation only (recorded in the hidden truth table).
 */
export interface CoordinationTest {
  owners: number;
  product_key: string;
  start_day: number;
  duration_days: number;
  move_pct: number;
  repeat_every_days?: number | null;
}
export interface AssumptionOut {
  path: string;
  value: number | string | null;
  source: "observed" | "estimated" | "assumption";
  evidence_id: string | null;
  note_uz: string;
}

export interface CounterfactualComparison {
  comparison_id: string;
  evaluation_id: string;
  observed_event_id: string;
  spec_ids: string[];
  paths: SimulatedPath[];
  fits: MechanismFit[];
  equivalent_groups: string[][];
  identification_limited: boolean;
  note_uz: string;
  data_class?: "simulation_output";
  created_at: string;
}
export interface SimulatedPath {
  mechanism: string;
  run_id: string;
  scenario_id: string;
  role: "baseline" | "scenario";
  spec_sha256: string;
  artifact_sha256: string | null;
  points: [unknown, unknown, ...unknown[]][];
  low?: number[] | null;
  high?: number[] | null;
  interval_label?: string | null;
}
export interface MechanismFit {
  mechanism: string;
  run_id: string;
  rmse_pp: number;
  end_change_diff_pp: number;
  timing_diff_days: number | null;
  within_tolerance: boolean;
}

/**
 * Simulation run ids only: the server loads each run's paths and stored spec from the simulation service. A run
 * belongs when its spec equals a spec issued for this event except for shock values, and its shock targets are
 * issued mechanisms (a baseline run has none); otherwise 422 counterfactual_spec_mismatch.
 */
export interface CounterfactualCompareRequest {
  /**
   * @minItems 1
   * @maxItems 12
   */
  run_ids: [string, ...string[]];
  product_key?: string | null;
  tolerance_pp?: number;
}

/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
export interface HypothesisRunOut {
  run_id: string;
  case_id: string;
  event_id: string;
  parent_run_id: string | null;
  trigger: "initial" | "recalculate" | "evidence_update" | "snapshot_update" | "registry_update";
  mode: "observed" | "synthetic_evaluation" | "simulation";
  snapshot_id: string;
  as_of: string;
  retrospective: boolean;
  retrospective_reasons_uz?: string[];
  source_dataset_versions: DatasetVersion[];
  registry_versions: {
    [k: string]: string;
  };
  methodology_version: string;
  code_version: string;
  method_versions: {
    [k: string]: string;
  };
  analyst_evidence_ids: string[];
  inherited_from?: {
    [k: string]: string;
  };
  status: "succeeded" | "partial";
  stale: boolean;
  stale_reasons_uz: string[];
  created_by: UserRef | null;
  created_at: string;
  evaluations: HypothesisEvaluation[];
}
/**
 * The comparison set behind a benchmark test (H01 common shock, H08, H09, H11).
 */
/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
export interface EvaluateRequest {
  event_id: string;
  /**
   * @maxItems 14
   */
  hypothesis_ids?: string[];
  as_of?: string | null;
  snapshot_id?: string | null;
  background?: boolean;
}

export interface RecalculateRequest {
  run_id: string;
  /**
   * @maxItems 14
   */
  hypothesis_ids?: string[];
  snapshot?: "parent" | "current";
  reason: string;
}

export interface EvidenceRequestReview {
  to: "proposed" | "requested" | "received" | "under_review" | "accepted" | "rejected" | "not_needed";
  note?: string | null;
  evidence_id?: string | null;
}

export interface EvaluationReview {
  kind: "note" | "accepted_for_case" | "disputed" | "needs_rerun";
  note: string;
}

/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
/**
 * An authorized record. It never changes an earlier run; it enters the next run of the hypotheses it names.
 *
 * The document is case evidence created by POST /cases/{id}/attachments (investigations computes its sha256 on the
 * server); the record references it. Records are checked against the event: entity of the event's dataset,
 * product key of the event's product, period overlapping [baseline start, as-of] (422 invalid_evidence_record).
 */
export interface AnalystEvidenceCreate {
  event_id: string;
  title: string;
  data_class: Provenance;
  /**
   * @minItems 1
   * @maxItems 14
   */
  hypothesis_ids: [string, ...string[]];
  request_id?: string | null;
  attachment_evidence_id?: string | null;
  /**
   * @maxItems 500
   */
  records?: (PromotionRecord | CostRecord | OwnershipRecord | LocationRecord)[];
  verified: boolean;
  supersedes?: string | null;
  note?: string | null;
}
export interface PromotionRecord {
  kind?: "promotion";
  entity_id: string;
  product_key: string;
  regular_price: number;
  promotional_price: number;
  promotion_start: string;
  promotion_end: string;
}
export interface CostRecord {
  kind?: "cost";
  entity_id: string;
  product_key?: string | null;
  cost_item: "procurement" | "inventory" | "logistics" | "operating";
  period_start: string;
  period_end: string;
  change_pct: number;
}
export interface OwnershipRecord {
  kind?: "ownership";
  entity_id: string;
  owner_id: string;
  relation: "branch_of" | "parent_subsidiary" | "common_owner" | "same_beneficial_owner";
}
export interface LocationRecord {
  kind?: "location";
  entity_id: string;
  latitude: number;
  longitude: number;
  district?: string | null;
}

/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
export interface HypothesisReport {
  case_id: string;
  run: HypothesisRunSummary;
  event: MarketEvent;
  matrix: MatrixRow[];
  evidence: EvidenceItem[];
  shared_evidence: SharedEvidence[];
  evidence_requests: EvidenceRequest[];
  data_classes: Provenance[];
  limitations_uz: string[];
  disclaimer_uz: string;
  generated_at: string;
}
/**
 * The regulatory registry position the product belongs to (obs.monitored_products), with its legal source.
 */
/**
 * Decision 22: a district is not a market. The definition says what the id is and what it is not.
 */
/**
 * How the workspace opens the original: lineage of observations, a stored analysis or a case record.
 */
/**
 * One request as the given run derived it (an append-only per-run snapshot: rank, reason, availability), with
 * the request's current review status and history (the only mutable part).
 */
/**
 * What to normalize. Exactly one origin with its reference; an analyst interval names the series itself.
 */
export interface MarketEventSource {
  origin: "signal" | "surveillance_episode" | "analyst_interval" | "simulation_run";
  signal_id?: string | null;
  episode_id?: string | null;
  simulation_run_id?: string | null;
  dataset_id?: string | null;
  product_key?: string | null;
  price_type?: string | null;
  /**
   * @maxItems 50
   */
  entity_ids?: string[];
  observation_start?: string | null;
  observation_end?: string | null;
  baseline_start?: string | null;
  event_type?:
    | (
        | "sudden_price_increase"
        | "persistent_price_increase"
        | "structural_change_point"
        | "repeated_parallel_movement"
        | "sharp_price_swing"
        | "abnormal_benchmark_deviation"
        | "offered_supply_reduction"
        | "unusual_auction_premium"
        | "regional_price_divergence"
        | "wholesale_retail_divergence"
        | "unusual_price_decrease"
        | "data_integrity_anomaly"
        | "analyst_interval"
        | "simulated_scenario"
      )
    | null;
  mode?: "observed" | "synthetic_evaluation" | "simulation";
  market_id?: string | null;
  note?: string | null;
}

export interface HypothesisDefinitionOut {
  hypothesis_id: string;
  family: string;
  title_uz: string;
  current_version: string;
  versions: HypothesisVersionOut[];
}
export interface HypothesisVersionOut {
  hypothesis_id: string;
  version: string;
  methodology_version: string;
  status: "active" | "retired";
  family: string;
  title_uz: string;
  title_en: string;
  mechanism_uz: string;
  applicable_event_types: (
    | "sudden_price_increase"
    | "persistent_price_increase"
    | "structural_change_point"
    | "repeated_parallel_movement"
    | "sharp_price_swing"
    | "abnormal_benchmark_deviation"
    | "offered_supply_reduction"
    | "unusual_auction_premium"
    | "regional_price_divergence"
    | "wholesale_retail_divergence"
    | "unusual_price_decrease"
    | "data_integrity_anomaly"
    | "analyst_interval"
    | "simulated_scenario"
  )[];
  applicable_market_types: ("exchange" | "wholesale" | "retail")[];
  required_observations: RequirementSpec[];
  minimum_data_requirements: RequirementSpec[];
  time_granularity: ("day" | "week" | "month")[];
  expected_implications_uz: string[];
  method_id: string;
  method_version: string;
  testing_methodology_uz: string;
  supporting_conditions_uz: string[];
  contradicting_conditions_uz: string[];
  known_confounders_uz: string[];
  alternative_hypothesis_ids: string[];
  falsification_conditions_uz: string[];
  applicability_restrictions_uz: string[];
  evidence_request_templates: EvidenceRequestTemplate[];
  counterfactual_mechanism:
    | (
        | "usd_uzs"
        | "inflation"
        | "wholesale_price"
        | "offered_supply"
        | "import_cost"
        | "fuel_transport"
        | "tax_tariff"
        | "seasonal_demand"
        | "local_demand"
        | "competitor_entry"
        | "competitor_exit"
        | "pricing_behavior"
      )
    | null;
  gates?: string[];
  content_sha256: string;
  created_at?: string | null;
}
export interface RequirementSpec {
  requirement_id: string;
  kind: "observation" | "history" | "factor" | "entity" | "ownership" | "document" | "location" | "calendar";
  label_uz: string;
  rule_uz: string;
  parameters?: {
    [k: string]: number | string | boolean | null;
  };
}
/**
 * Registry data from which the action planner derives requests. A request exists only when its prerequisite is
 * unmet or its test is unresolved for a concrete event; nothing is generated because it sounds convincing.
 */
export interface EvidenceRequestTemplate {
  template_id: string;
  requirement_id: string;
  requested_evidence_uz: string;
  reason_uz: string;
  expected_value_uz: string;
  distinguishes: string[];
  default_availability:
    | "available_in_snapshot"
    | "public_source_not_ingested"
    | "requires_authorization"
    | "analyst_can_provide"
    | "not_in_platform";
  operational_relevance: number;
  practical_availability: number;
}

/**
 * Data class (directive 04). Carried by every record, dataset, analysis, API response, chart and export.
 *
 * Groups, controls and baselines are single-class. Observed-family inputs (observed_public, observed_authorized,
 * aggregated_observations) may feed one explanation with lineage; its outputs are estimated_parameters.
 * synthetic_evaluation and simulation_output never enter an observed analysis; observed data enters a simulation only
 * as calibration targets or parameters, with lineage.
 */
export interface AnalystEvidenceOut {
  record_id: string;
  case_id: string;
  event_id: string;
  title: string;
  data_class: Provenance;
  hypothesis_ids: string[];
  request_id: string | null;
  attachment_evidence_id: string | null;
  document_sha256: string | null;
  records: (PromotionRecord | CostRecord | OwnershipRecord | LocationRecord)[];
  verified: boolean;
  verified_by: UserRef | null;
  verified_at: string | null;
  status: "active" | "superseded" | "withdrawn";
  supersedes: string | null;
  superseded_by: string | null;
  withdrawn_reason: string | null;
  content_sha256: string;
  note: string | null;
  created_by: UserRef;
  created_at: string;
}
export interface AnalystEvidenceWithdraw {
  reason: string;
}
