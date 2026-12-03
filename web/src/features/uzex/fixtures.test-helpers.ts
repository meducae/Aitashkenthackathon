/**
 * Test-only fixtures for the surveillance screens, shaped like the API contract. Never imported by app code (the
 * file name keeps it out of the app's imports by convention; vitest picks up only *.test.ts files).
 */
import type {
  EnterpriseSeries,
  Episode,
  LegendItem,
  MatrixCell,
  MatrixResponse,
  MatrixRow,
  SurveillanceDataset,
  SurveillanceSignal,
} from './types'

export const DATES = ['2024-01-02', '2024-01-03', '2024-01-04', '2024-01-05', '2024-01-06', '2024-01-08']

export const LEGEND: LegendItem[] = [
  { flag: 'increase', tone: 'neutral', meaning_uz: 'Narx oshdi', condition: 'r_t > min_move' },
  { flag: 'decrease', tone: 'neutral', meaning_uz: 'Narx tushdi', condition: 'r_t < -min_move' },
  { flag: 'unchanged', tone: 'neutral', meaning_uz: 'O‘zgarmadi', condition: 'r_t = 0' },
  { flag: 'episode_start', tone: 'neutral', meaning_uz: 'Epizod boshi', condition: 'birinchi o‘sish' },
  { flag: 'episode', tone: 'neutral', meaning_uz: 'Epizod ichida', condition: 'ketma-ket o‘sish' },
  {
    flag: 'sudden_increase',
    tone: 'flag',
    meaning_uz: 'Keskin o‘sish',
    condition: 'r_t ≥ 5% (sudden_increase v1)',
    legal_basis: null,
  },
]

function cell(date: string, price: string | null, change: number | null, flags: MatrixCell['flags'], status: MatrixCell['status'] = 'observed'): MatrixCell {
  return {
    date,
    status,
    price,
    change_pct: change,
    change_abs: null,
    flags,
    observation_ids: price ? [`obs-${date}`] : [],
  }
}

export function row(overrides: Partial<MatrixRow> = {}): MatrixRow {
  return {
    region_id: null,
    region_label: null,
    series_key: 'ds|E1|sugar|range_min',
    entity_id: 'E1',
    entity_label: 'Korxona E1',
    owner_id: 'O1',
    owner_verified: true,
    product_key: 'sugar',
    spec_label: 'TS-2, 50 kg',
    price_type: 'range_min',
    price_unit_label: 'so‘m/t',
    cells: [
      cell('2024-01-02', '1000', null, []),
      cell('2024-01-03', '1010', 1, ['increase', 'episode_start']),
      cell('2024-01-04', null, null, [], 'missing'),
      cell('2024-01-05', '1080', 6.93, ['increase', 'episode', 'sudden_increase']),
      cell('2024-01-06', null, null, [], 'non_trading'),
      cell('2024-01-08', '1080', 0, ['unchanged']),
    ],
    last_price: '1080',
    last_change_pct: 0,
    consecutive_increases: 0,
    period_change_pct: 8,
    current_episode: null,
    episodes_in_window: 1,
    ...overrides,
  }
}

export function matrix(rows: MatrixRow[] = [row()], overrides: Partial<MatrixResponse> = {}): MatrixResponse {
  return {
    mode: 'strict',
    min_move_pct: 0.01,
    context: {
      dataset_id: 'uzex_sugar',
      dataset_label: 'uzex.uz shakar monitoringi',
      provenance: 'observed_public',
      coverage_start: '2024-01-02',
      coverage_end: '2024-01-08',
    },
    dates: DATES,
    calendar: Object.fromEntries(DATES.map((d) => [d, d !== '2024-01-06'])),
    rows,
    total_rows: rows.length,
    limit: 100,
    offset: 0,
    rules: [
      {
        rule_id: 'sudden_increase',
        version: 'v1',
        params: { threshold_pct: 5 },
        description_uz: 'Keskin kunlik o‘sish',
        legal_basis: null,
        active: true,
      },
    ],
    legend: LEGEND,
    limitations: ['Savdo taqvimi kuzatilgan faollikdan olingan.'],
    ...overrides,
  }
}

export const DATASETS: SurveillanceDataset[] = [
  {
    dataset_id: 'uzex_sugar',
    label: 'uzex.uz shakar monitoringi',
    data_class: 'observed_public',
    price_types: [
      { price_type: 'range_min', label_uz: 'Minimal narx', primary: true },
      { price_type: 'range_max', label_uz: 'Maksimal narx', primary: false },
    ],
    products: [{ product_key: 'sugar', label: 'Shakar', registry_ids: ['exchange_listed', 'essential_goods'] }],
    entities: [{ entity_id: 'E1', entity_label: 'Korxona E1' }],
    coverage_start: '2024-01-02',
    coverage_end: '2024-12-31',
    series_count: 4,
    source_url: 'https://www.uzex.uz',
  },
  {
    dataset_id: 'uzex_registry_sample',
    label: 'Tashkilotchi namunasi',
    data_class: 'synthetic_evaluation',
    price_types: [{ price_type: 'executed', label_uz: 'Bitim narxi', primary: true }],
    products: [],
    entities: [],
    coverage_start: '2024-01-01',
    coverage_end: '2024-12-31',
    series_count: 900,
    source_url: null,
  },
]

export function episode(overrides: Partial<Episode> = {}): Episode {
  return {
    id: 'ep1',
    episode_key: 'E1:2024-01-03',
    dataset_id: 'uzex_sugar',
    data_class: 'observed_public',
    series_key: 'ds|E1|sugar|range_min',
    entity_id: 'E1',
    entity_label: 'Korxona E1',
    product_key: 'sugar',
    price_type: 'range_min',
    mode: 'strict',
    before_date: '2024-01-02',
    start_date: '2024-01-03',
    end_date: '2024-01-05',
    before_price: '1000',
    end_price: '1080',
    cumulative_pct: 8,
    increases: 2,
    observed_days: 3,
    calendar_days: 4,
    missing_trading_days: 1,
    status: 'closed',
    rule_version: 'v1',
    observation_ids: ['obs-2024-01-03', 'obs-2024-01-05'],
    ...overrides,
  }
}

export function signal(overrides: Partial<SurveillanceSignal> = {}): SurveillanceSignal {
  return {
    id: 's1',
    signal_key: 'sudden:E1:2024-01-05',
    kind: 'sudden_price_increase',
    data_class: 'observed_public',
    title: 'Keskin kunlik o‘sish',
    entity_id: 'E1',
    series_key: 'ds|E1|sugar|range_min',
    price_type: 'range_min',
    entity_label: 'Korxona E1',
    product_key: 'sugar',
    start_date: '2024-01-05',
    end_date: '2024-01-05',
    observed: { change_pct: 6.93 },
    threshold: { threshold_pct: 5 },
    baseline: { previous_price: '1010' },
    method: 'r_t = 100 × (P_t / P_prev − 1)',
    rule_version: 'v1',
    data_quality: { missing_trading_days: 1 },
    alternatives: [{ factor: 'xom ashyo narxi', status: 'tekshirilmagan' }],
    recommendation_uz: 'Sotuvchidan narx asoslarini so‘rang.',
    evidence_observation_ids: ['obs-2024-01-03', 'obs-2024-01-05'],
    priority_tier: 'medium',
    ...overrides,
  }
}

export function enterpriseSeries(overrides: Partial<EnterpriseSeries> = {}): EnterpriseSeries {
  const r = row()
  return {
    context: matrix().context,
    series_key: r.series_key,
    entity_id: r.entity_id,
    entity_label: r.entity_label,
    owner_id: r.owner_id,
    owner_verified: r.owner_verified,
    product_key: r.product_key,
    spec_label: r.spec_label,
    price_type: r.price_type,
    price_unit_label: r.price_unit_label,
    points: r.cells,
    episodes: [episode()],
    signals: [signal()],
    ...overrides,
  }
}
