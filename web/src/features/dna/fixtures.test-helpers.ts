/** Contract-shaped test fixtures for the Market DNA screens (tests only). */
import type { LineageOut } from '../shared/sourcesApi'
import type {
  AnalyticResult,
  DecisionHistoryOut,
  DecisionRow,
  ExplanationOut,
  ObservationDatasetOut,
  PriceDecision,
} from './api'

export function dataset(over: Partial<ObservationDatasetOut> = {}): ObservationDatasetOut {
  return {
    dataset_id: 'retail_shelf',
    label: 'Do‘kon javon narxlari',
    data_class: 'observed_authorized',
    demo: false,
    market_type: 'retail',
    entity_level: 'seller',
    geography: 'district',
    freq: 'day',
    product_keys: [{ product_key: 'sugar', label: 'Shakar', spec_label: null }],
    price_types: [{ price_type: 'retail_shelf', label_uz: 'Javon narxi', primary: true }],
    price_unit_label: 'so‘m/kg',
    coverage_start: '2025-01-02',
    coverage_end: '2025-06-24',
    source_url: null,
    ...over,
  }
}

export const DATASETS: ObservationDatasetOut[] = [
  dataset(),
  dataset({ dataset_id: 'siat_retail', label: 'SIAT chakana narxlari', entity_level: 'product', data_class: 'observed_public' }),
  dataset({ dataset_id: 'uzex_registry_sample', label: 'Tashkilotchi namunasi', data_class: 'synthetic_evaluation' }),
]

export function unitsResult(over: Partial<AnalyticResult> = {}): AnalyticResult {
  return {
    kind: 'market_dna.units',
    title_uz: 'Birliklar',
    context: { dataset_id: 'retail_shelf', dataset_label: 'Do‘kon javon narxlari', provenance: 'observed_authorized', demo: false },
    params: {},
    eligibility: { eligible: true },
    tables: [
      {
        name: 'units',
        title_uz: 'Birliklar',
        columns: [
          'entity_id',
          'entity_label',
          'entity_type',
          'owner_id',
          'region_id',
          'district',
          'price_types',
          'posted',
          'products',
          'observations',
          'first_date',
          'last_date',
        ].map((name) => ({ name, type: 'string', role: 'dimension', label_uz: name })),
        rows: [
          ['E1', 'Do‘kon 1', 'store', 'OWN-A', 'toshkent_sh', 'Yashnobod', 'retail_shelf', true, 1, 120, '2025-01-02', '2025-06-24'],
          ['E2', 'Do‘kon 2', 'store', null, 'toshkent_sh', null, 'retail_avg', false, 1, 30, '2025-01-06', '2025-06-23'],
        ],
        row_count: 2,
        truncated: false,
      },
    ],
    facts: [
      { name: 'units', label_uz: 'Birliklar', value: 2, exact: true },
      { name: 'aggregates_left_out', label_uz: 'Agregatlar', value: 1, exact: true },
      { name: 'last_date', label_uz: 'Oxirgi kuzatuv', value: '2025-06-24', exact: true },
    ],
    method: { method_id: 'market_dna', version: 'market_dna/1.1.0', description_uz: 'Birliklar ro‘yxati.' },
    computed_at: '2026-12-02T08:00:00Z',
    ...over,
  }
}

export function row(date: string, price: string, id = `E1:${date}`): DecisionRow {
  return { dataset_id: 'retail_shelf', observation_id: id, obs_date: date, price, file_id: 'f1', line: 10 }
}

export function decision(over: Partial<PriceDecision> = {}): PriceDecision {
  return {
    obs_date: '2025-04-01',
    previous_date: '2025-03-31',
    previous_price: 10000,
    price: 10800,
    change: 800,
    change_pct: 8,
    direction: 'up',
    consecutive_rises: 1,
    rise_started: '2025-04-01',
    rows: [row('2025-03-31', '10000'), row('2025-04-01', '10800')],
    usd_uzs: null,
    ...over,
  }
}

export function history(over: Partial<DecisionHistoryOut> = {}): DecisionHistoryOut {
  return {
    context: { dataset_id: 'retail_shelf', dataset_label: 'Do‘kon javon narxlari', provenance: 'observed_authorized', demo: false },
    origin: 'authorized_source',
    origin_label_uz: 'Ruxsat bilan olingan manba: Do‘kon javon narxlari',
    series_kind: 'posted',
    series_kind_label_uz: 'Do‘kon e’lon qilgan narx',
    entity_id: 'E1',
    entity_label: 'Do‘kon 1',
    owner_id: 'OWN-A',
    product_key: 'sugar',
    price_type: 'retail_shelf',
    unit_label: 'so‘m/kg',
    freq: 'day',
    first_date: '2025-01-02',
    last_date: '2025-06-24',
    as_of: '2025-06-24',
    stale: false,
    stale_reason_uz: null,
    observations: 120,
    valid_intervals: 110,
    changes: 4,
    ups: 3,
    downs: 1,
    unchanged: 106,
    up_frequency: 0.0273,
    up_frequency_ci: { ci_low: 0.009, ci_high: 0.077 },
    down_frequency: 0.0091,
    down_frequency_ci: { ci_low: 0.0016, ci_high: 0.05 },
    typical_step_pct: 7.5,
    typical_step_abs: 750,
    median_up_pct: 8,
    median_down_pct: -5,
    decisions: [decision({ obs_date: '2025-02-03', previous_date: '2025-02-01', price: 10000, previous_price: 9400, change_pct: 6.38, rows: [row('2025-02-01', '9400'), row('2025-02-03', '10000')] }), decision()],
    events: [
      {
        obs_date: '2025-03-03',
        kind: 'promo_started',
        note_uz: 'Chegirma boshlandi: «aksiya».',
        source: 'kuzatuv qatori',
        rows: [row('2025-02-28', '10000'), row('2025-03-03', '9000')],
      },
    ],
    parallel_moves: [
      {
        obs_date: '2025-04-01',
        direction: 'up',
        change_pct: 8,
        peers: [
          { entity_id: 'E3', entity_label: 'Do‘kon 3', change_pct: 8, same_owner: false, rows: [row('2025-04-01', '10800', 'E3:2025-04-01')] },
          { entity_id: 'E4', entity_label: 'Do‘kon 4', change_pct: 8, same_owner: true, rows: [row('2025-04-01', '10800', 'E4:2025-04-01')] },
        ],
        peers_total: 2,
        independent_peers: 1,
        expected_same_way: 0.03,
        p_value: 0.000004,
        question_uz: 'Do‘kon 3 ham shu kuni narxni 8 % oshirgan: mustaqil sabab bormi?',
      },
    ],
    model_version: 'market_dna/1.1.0',
    // The series behind the decisions: 2 and 3 February, then a gap (no observation in between), 31 March, 1 April.
    periods: [
      { period: '2025-02-01', price: 9400, observation_ids: ['E1:2025-02-01'], missing_from: null },
      { period: '2025-02-03', price: 10000, observation_ids: ['E1:2025-02-03'], missing_from: null },
      { period: '2025-03-31', price: 10000, observation_ids: ['E1:2025-03-31'], missing_from: '2025-02-04' },
      { period: '2025-04-01', price: 10800, observation_ids: ['E1:2025-04-01'], missing_from: null },
    ],
    requested_as_of: null,
    retrospective: false,
    retrospective_reasons_uz: [],
    limitations: ['Kuzatuvlar faqat ish kunlari.'],
    ...over,
  }
}

export function lineage(observationId: string): LineageOut {
  const date = observationId.split(':')[1] ?? '2025-04-01'
  return {
    dataset_id: 'retail_shelf',
    data_class: 'observed_authorized',
    observation_id: observationId,
    table: 'obs.price_observations',
    obs_date: date,
    entity_label: 'Do‘kon 1',
    product_key: 'sugar',
    price_type: 'retail_shelf',
    value: date === '2025-03-31' ? '10000' : '10800',
    unit_label: 'so‘m/kg',
    reliability_state: 'accepted',
    line: 10,
    file: { file_id: 'f1', name: 'dokon.csv', sha256: 'cd'.repeat(32), bytes: 2048, rows: 240, origin_ref: null },
    ingestion_runs: [{ id: 'r', status: 'succeeded', mode: 'full', started_at: null, finished_at: '2026-12-02T08:35:00Z' }],
    raw: { sana: date, narx: date === '2025-03-31' ? '10000' : '10800' },
    snapshot_id: 's',
  } as LineageOut
}

/** A stored explanation run of Do‘kon 1's 1 April 2025 rise (contract shape; values are test values). Its class is
 * what the server stores for a run on observed prices (obs_series.output_class): estimated_parameters. */
export function explanationRun(over: Partial<ExplanationOut> = {}): ExplanationOut {
  return {
    id: 'run-1',
    context: { dataset_id: 'retail_shelf', dataset_label: 'Do‘kon javon narxlari', provenance: 'estimated_parameters', as_of: '2025-06-24T10:00:00+05:00', demo: false },
    product_key: 'sugar',
    entity_label: 'Do‘kon 1',
    event_start: '2025-04-01',
    event_end: '2025-04-01',
    observed_change_pct: 8,
    expected_change_pct: 1.186989,
    residual_change_pct: 6.733089,
    prediction_interval: { se: 0.01, ci_low: -0.8, ci_high: 3.2, level: 0.95, method: 'k·σ² + parametrlar' },
    decomposition_valid: true,
    factors: [
      {
        factor: 'trend',
        factor_class: 'internal',
        evidence_state: 'consistent_with_available_data',
        contribution_log: 0.001,
        contribution_pct: 0.1,
        interval: { se: 0.002, ci_low: -0.003, ci_high: 0.005 },
        details: { label_uz: 'Hodisagacha o‘rtacha o‘zgarish (drift)', state_uz: 'Mavjud ma’lumotga zid emas', minor_contribution: 0.013 },
      },
      {
        factor: 'usd_uzs',
        factor_class: 'external',
        evidence_state: 'supported_by_available_data',
        contribution_log: 0.0108,
        contribution_pct: 1.09,
        interval: { se: 0.004, ci_low: 0.003, ci_high: 0.0186 },
        details: { label_uz: 'USD/UZS rasmiy kursi', state_uz: 'Mavjud ma’lumot tasdiqlaydi' },
      },
      {
        factor: 'wholesale_price',
        factor_class: 'external',
        evidence_state: 'not_evaluated',
        contribution_log: null,
        contribution_pct: null,
        interval: null,
        details: { label_uz: 'Ulgurji (birja) narx', state_uz: 'Baholanmagan', reason: '«sugar» uchun mos sinfdagi ulgurji yoki birja narxi yo‘q' },
      },
    ],
    unavailable_variables: [
      { factor: 'procurement_costs', label_uz: 'Xarid (tannarx) xarajatlari', missing_source: 'xarid narxlari manbasi ulanmagan' },
    ],
    benchmark: {
      rule: 'Shu maʼlumotlar to‘plamidagi boshqa mustaqil birliklar medianasi',
      members: [{ unit: 'OWN-B', entities: 'Do‘kon 3' }],
      excluded: [{ entity: 'Do‘kon 1', reason: 'izohlanayotgan birlik' }],
      members_in_event_min: 2,
      observed_change_pct: 0.5,
    },
    diagnostics: {
      freq: 'day',
      base_period: '2025-03-31',
      end_period: '2025-04-01',
      event_steps: 1,
      training_rows: 60,
      lags: 1,
      oos_rmse: 0.0041,
      null_oos_rmse: 0.005,
      oos_skill: 0.18,
      drivers_in_model: 'trend, usd_uzs',
    },
    model_version: 'explanation/1.2.0',
    limitations: ['Qoldiq — mavjud maʼlumot izohlamagan qism.'],
    path: [
      { period: '2025-03-31', observed_log: 0, expected_log: 0, expected_low_log: 0, expected_high_log: 0, contributions: [], residual_log: 0, n_obs: 1 },
      { period: '2025-04-01', observed_log: 0.077, expected_log: 0.0119, expected_low_log: -0.008, expected_high_log: 0.0315, contributions: [], residual_log: 0.0651, n_obs: 1 },
    ],
    base_price: 12000,
    unit_label: 'so‘m/kg',
    dna_parameter_set_id: null,
    model_comparison: [
      { model: 'drivers', label_uz: 'Omillar modeli (taqsimlangan lag, HAC)', oos_rmse: 0.0041, n: 44, mse_diff: 0, mse_diff_se: 0 },
      { model: 'drift', label_uz: 'Faqat drift (o‘rtacha o‘zgarish)', oos_rmse: 0.005, n: 44, mse_diff: 0.0000082, mse_diff_se: 0.0000021 },
      { model: 'zero_change', label_uz: 'O‘zgarishsiz (tasodifiy sayr)', oos_rmse: 0.0042, n: 44, mse_diff: 0.0000008, mse_diff_se: 0.0000019 },
      { model: 'seasonal_naive', label_uz: 'Mavsumiy naive (bir yil oldingi o‘zgarish)', oos_rmse: null, n: 0, mse_diff: null, mse_diff_se: null, note_uz: '52 davr oldingi o‘zgarish hamma tekshiruv nuqtasida kuzatilmagan' },
    ],
    attribution_defensible: true,
    attribution_note_uz: null,
    ...over,
  }
}
