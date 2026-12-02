/**
 * Test-only fixtures shaped by the hypotheses contract draft (contract.draft.ts) and the generated ExplanationOut.
 * Never imported by app code. Values are made up for the tests and say nothing about any market.
 */
import type { ExplanationOut } from '../../api/generated/contracts'
import type { CaseRef } from './api'
import type {
  EvidenceGraph,
  EvidenceItem,
  EvidenceRequest,
  HypothesisEvaluation,
  HypothesisMatrix,
  HypothesisRunSummary,
  MarketEvent,
  MatrixRow,
  ObservedExpected,
  RecommendedActions,
} from './contract.draft'

const SHA = 'a'.repeat(64)
const USER = { id: 'u1', username: 'tahlilchi', display_name: 'Test tahlilchi' }

export const CASE: CaseRef = {
  id: 'case-1',
  number: 'T-2026-0001',
  title: 'Test tekshiruvi',
  status: 'in_review',
  data_classes: ['observed_public'],
  signals: [
    {
      signal_key: 'sk1',
      signal_id: 'sig-1',
      title: 'Test signali',
      kind: 'sudden_price_increase',
      data_class: 'observed_public',
      dataset_id: 'test_dataset',
      engine: 'surveillance',
      product_key: 'test~product',
      period_start: '2026-11-03',
      period_end: '2026-11-04',
    },
  ],
  permissions: ['edit'],
}

export const EVENT: MarketEvent = {
  event_id: 'ev-1',
  case_id: 'case-1',
  event_type: 'sudden_price_increase',
  source: { origin: 'surveillance_signal', signal_id: 'sig-1', signal_key: 'sk1' },
  mode: 'observed',
  product_id: 'p1',
  product_key: 'test~product',
  product_label: 'Test mahsulot',
  product_specification: { spec_label: 'Test spetsifikatsiya' },
  regulatory_entries: [],
  market_type: 'exchange',
  price_type: 'range_min',
  price_class: 'range_bound',
  currency: 'UZS',
  unit: 't',
  price_unit_label: 'so‘m/t',
  enterprise_ids: ['E1'],
  enterprise_labels: ['S-001'],
  independent_owner_ids: [],
  owner_verification: 'not_verified',
  geographic_market: { market_id: 'exchange:test', region_id: null, district: null, definition_uz: 'Test birja bozori' },
  observation_start: '2026-11-03',
  observation_end: '2026-11-04',
  duration_days: 2,
  baseline_period: { start: '2026-11-02', end: '2026-11-02', definition_uz: 'hodisadan oldingi oxirgi kuzatuv' },
  observation_frequency: 'day',
  price_before: '100.0000',
  price_after: '112.0000',
  absolute_change: '12.0000',
  percentage_change: 12,
  source_dataset_ids: ['test_dataset'],
  source_dataset_versions: [{ dataset_id: 'test_dataset', data_class: 'observed_public', snapshot_id: 'snp-1' }],
  source_observation_ids: ['o1', 'o2', 'o3'],
  source_observation_count: 3,
  data_origin: 'observed_public',
  data_quality_status: 'passed',
  data_quality_notes: [],
  observation_coverage: { observed: 3, expected: 3, missing: 0, calendar_id: null, calendar_basis: 'observed_activity', gaps: [] },
  detector_version: 'sudden_increase v1',
  detection_configuration: {},
  snapshot_id: 'snp-1',
}

export const RUN: HypothesisRunSummary = {
  run_id: 'run-1',
  case_id: 'case-1',
  event_id: 'ev-1',
  parent_run_id: null,
  trigger: 'initial',
  mode: 'observed',
  snapshot_id: 'snp-1',
  as_of: '2026-11-04',
  registry_versions: { H01: '1.0.0' },
  methodology_version: 'm1',
  analyst_evidence_ids: [],
  status: 'succeeded',
  stale: false,
  stale_reasons_uz: [],
  created_by: USER,
  created_at: '2026-12-01T10:00:00Z',
}

export function row(overrides: Partial<MatrixRow>): MatrixRow {
  return {
    evaluation_id: `eval-${overrides.hypothesis_id ?? 'H01'}`,
    hypothesis_id: 'H01',
    hypothesis_version: '1.0.0',
    title_uz: 'Test gipoteza',
    mechanism_uz: 'Test mexanizmi',
    family: 'cost',
    evaluation_status: 'EVALUATED',
    evidence_assessment: 'SUPPORTING_EVIDENCE',
    status_reason_uz: 'Test sababi',
    supporting_evidence_ids: [],
    contradicting_evidence_ids: [],
    shared_evidence_ids: [],
    missing_data: [],
    method_id: 'test_method',
    method_version: '1.0.0',
    competing_hypothesis_ids: [],
    gated_by: [],
    next_request_id: null,
    data_origin: 'observed_public',
    ...overrides,
  }
}

export const ROWS: MatrixRow[] = [
  row({ hypothesis_id: 'H01', title_uz: 'Umumiy ulgurji xarajat shoki', supporting_evidence_ids: ['evd-1'], shared_evidence_ids: ['evd-1'] }),
  row({ hypothesis_id: 'H02', title_uz: 'Valyuta kursi uzatilishi', supporting_evidence_ids: ['evd-1'], shared_evidence_ids: ['evd-1'] }),
  row({
    hypothesis_id: 'H03',
    title_uz: 'Umumiy inflyatsiya bosimi',
    evaluation_status: 'INSUFFICIENT_DATA',
    evidence_assessment: null,
    missing_data: [{ requirement_id: 'H03.R1', label_uz: 'Rasmiy ISN qatori', met: false, detail_uz: 'Yuklanmagan', availability: 'public_source_not_ingested' }],
    next_request_id: 'req-1',
  }),
  row({ hypothesis_id: 'H11', title_uz: 'G‘ayrioddiy qoldiq sinxronligi', evidence_assessment: 'INCONCLUSIVE' }),
  row({ hypothesis_id: 'H14', title_uz: 'Ma’lumot yaxlitligi xatosi', evaluation_status: 'FAILED', evidence_assessment: null }),
]

export const MATRIX: HypothesisMatrix = {
  case_id: 'case-1',
  event: EVENT,
  run: RUN,
  rows: ROWS,
  note_uz: 'Baholash — tahlil uchun yo‘nalish; huquqbuzarlik xulosasi emas. Ehtimollik berilmaydi.',
}

export const EVIDENCE: EvidenceItem = {
  evidence_id: 'evd-1',
  run_id: 'run-1',
  case_id: 'case-1',
  kind: 'source_observations',
  epistemic_type: 'observed',
  data_class: 'observed_public',
  title_uz: 'Hodisa kuzatuvlari',
  values: { change_pct: 12 },
  units: { change_pct: '%' },
  dataset_id: 'test_dataset',
  dataset_version: { dataset_id: 'test_dataset', data_class: 'observed_public', snapshot_id: 'snp-1' },
  observation_ids: ['o1', 'o2'],
  observation_count: 2,
  observation_period: { start: '2026-11-02', end: '2026-11-04' },
  method_id: 'price_episode',
  method_version: 'v2',
  model_version: null,
  limitations_uz: ['Test cheklovi'],
  shared_key: 'k1',
  used_by: ['H01', 'H02'],
  open_ref: { kind: 'lineage', dataset_id: 'test_dataset', observation_ids: ['o1', 'o2'] },
  content_sha256: SHA,
}

export const GRAPH: EvidenceGraph = {
  case_id: 'case-1',
  run_id: 'run-1',
  event_id: 'ev-1',
  nodes: [],
  relationships: [],
  evidence: [EVIDENCE],
  shared_evidence: [{ evidence_id: 'evd-1', hypothesis_ids: ['H01', 'H02'], note_uz: 'bitta dalil' }],
}

export const EVALUATION: HypothesisEvaluation = {
  evaluation_id: 'eval-H01',
  run_id: 'run-1',
  investigation_id: 'case-1',
  event_id: 'ev-1',
  hypothesis_id: 'H01',
  hypothesis_version: '1.0.0',
  methodology_version: 'm1',
  title_uz: 'Umumiy ulgurji xarajat shoki',
  mechanism_uz: 'Test mexanizmi',
  evaluation_status: 'EVALUATED',
  evidence_assessment: 'SUPPORTING_EVIDENCE',
  status_reason_uz: 'Test sababi',
  method_id: 'test_method',
  method_version: '1.0.0',
  applicability_reason_uz: 'Test qo‘llanilishi',
  gated_by: [],
  required_data: [],
  available_data: [],
  missing_data: [],
  supporting_evidence: [{ evidence_id: 'evd-1', relationship: 'SUPPORTS', shared_with: ['H02'], independent: false }],
  contradicting_evidence: [],
  consistent_evidence: [],
  unresolved_evidence: [],
  tests: [{ test_id: 'H01.t1', label_uz: 'Test testi', method_id: 'm', method_version: '1', outcome: 'supports', statistics: { n: 3 }, reason_uz: 'Test', evidence_ids: ['evd-1'] }],
  computed_metrics: [],
  benchmark_reference: null,
  model_reference: null,
  uncertainty: [],
  observation_coverage: null,
  confounding_factors_uz: [],
  competing_hypothesis_ids: ['H02'],
  limitations_uz: [],
  recommended_evidence_requests: [],
  recommended_analytical_actions: [],
  source_observation_ids: [],
  source_observation_count: 3,
  source_dataset_versions: [],
  data_origin: 'observed_public',
  mode: 'observed',
  as_of: '2026-11-04',
  snapshot_id: 'snp-1',
  execution_timestamp: '2026-12-01T10:00:00Z',
  result_sha256: SHA,
  reviews: [],
}

export function oe(expected: boolean): ObservedExpected {
  return {
    case_id: 'case-1',
    event_id: 'ev-1',
    run_id: 'run-1',
    price_type: 'range_min',
    unit: 'so‘m/t',
    freq: 'day',
    data_class: 'observed_public',
    observed: [
      { date: '2026-11-02', value: 100, observation_id: 'o1' },
      { date: '2026-11-03', value: 104, observation_id: 'o2' },
      { date: '2026-11-04', value: 112, observation_id: 'o3' },
    ],
    event_markers: [{ date: '2026-11-03', kind: 'start', label_uz: 'Boshlanish' }],
    expected: expected
      ? {
          base_date: '2026-11-02',
          end_date: '2026-11-04',
          expected_change_pct: 2,
          interval: { ci_low: -1, ci_high: 5, level: 0.95 },
          residual_change_pct: 9.8,
          residual_z: 2.4,
          model: { kind: 'price_explanation', id: 'expl-1', model_version: 'expl 1.1.0' },
        }
      : null,
    expected_unavailable_reason_uz: expected ? null : 'Moslash oynasida kuzatuvlar yetarli emas.',
    factor_timeline: [],
  }
}

export function explanation(valid: boolean): ExplanationOut {
  return {
    id: 'expl-1',
    context: { dataset_id: 'test_dataset', dataset_label: 'Test', provenance: 'observed_public' },
    product_key: 'test~product',
    entity_label: 'S-001',
    event_start: '2026-11-02',
    event_end: '2026-11-04',
    observed_change_pct: 12,
    expected_change_pct: 2,
    residual_change_pct: 9.8,
    prediction_interval: { ci_low: -1, ci_high: 5, level: 0.95 },
    decomposition_valid: valid,
    factors: [
      {
        factor: 'wholesale_price',
        factor_class: 'external',
        evidence_state: 'supported_by_available_data',
        contribution_log: 0.0198,
        contribution_pct: 2,
        interval: { ci_low: 0.01, ci_high: 0.03, level: 0.95 },
        details: { label_uz: 'Ulgurji narx', state_uz: 'Mavjud ma’lumot tasdiqlaydi' },
      },
    ],
    unavailable_variables: [],
    benchmark: {},
    diagnostics: { decomposition_check: 0 },
    model_version: 'expl 1.1.0',
    limitations: ['Test model cheklovi'],
  }
}

export function request(overrides: Partial<EvidenceRequest>): EvidenceRequest {
  return {
    request_id: 'req-1',
    request_key: 'k',
    case_id: 'case-1',
    run_id: 'run-1',
    event_id: 'ev-1',
    template_id: 'H03.cpi',
    requested_evidence_uz: 'Rasmiy ISN qatorini yuklash',
    reason_uz: 'H03 talab qiladi',
    hypothesis_ids: ['H03'],
    requirement_id: 'H03.R1',
    test_id: null,
    expected_value_uz: 'H03 ni baholash imkoni',
    distinguishes: ['H01', 'H03'],
    required_period: { start: '2026-10-01', end: '2026-11-04' },
    required_product_specification: {},
    relevant_enterprise_ids: [],
    current_availability: 'public_source_not_ingested',
    review_status: 'proposed',
    priority_rank: 1,
    priority_reason_uz: 'ikki tushuntirishni ajratadi',
    priority_components: { distinguishing: 2, operational: 2, availability: 2 },
    history: [],
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    ...overrides,
  }
}

export const ACTIONS: RecommendedActions = {
  case_id: 'case-1',
  run_id: 'run-1',
  evidence_requests: [request({ request_id: 'req-2', priority_rank: 2, requested_evidence_uz: 'Xarid hisob-fakturalari', review_status: 'requested' }), request({})],
  analytical_actions: [],
  note_uz: 'Tizim korxonalarga murojaat qilmaydi va qaror chiqarmaydi; harakatlar vakolatli xodim tomonidan.',
}
