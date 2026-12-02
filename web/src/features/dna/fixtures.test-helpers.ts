/** Contract-shaped test fixtures for the Market DNA screens (tests only). */
import type { LineageOut } from '../shared/sourcesApi'
import type { AnalyticResult, DecisionHistoryOut, DecisionRow, ObservationDatasetOut, PriceDecision } from './api'

export function dataset(over: Partial<ObservationDatasetOut> = {}): ObservationDatasetOut {
  return {
    dataset_id: 'retail_shelf',
    label: 'Do‘kon javon narxlari',
    data_class: 'observed_authorized',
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
    context: { dataset_id: 'retail_shelf', dataset_label: 'Do‘kon javon narxlari', provenance: 'observed_authorized' },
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
    context: { dataset_id: 'retail_shelf', dataset_label: 'Do‘kon javon narxlari', provenance: 'observed_authorized' },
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
