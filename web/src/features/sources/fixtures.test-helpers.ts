/** Test-only responses for /manbalar, typed against the generated API so a contract change breaks the build. */
import type {
  CalibrationRunOut,
  DatasetInventoryOut,
  DatasetQualityOut,
  DocumentOut,
  IngestionRunDetail,
  IngestionRunOut,
  Page,
  ParameterSetOut,
  SnapshotOut,
  SourceOut,
} from './api'

const NETWORK_OFF = 'Jonli yangilash o‘chirilgan (sinov): ma’lumot saqlangan fayllardan.'

function source(id: string, over: Partial<SourceOut>): SourceOut {
  return {
    id,
    name: id,
    kind: 'http_public',
    provenance: 'observed_public',
    adapter: id,
    adapter_version: '1',
    integration_state: 'manual_upload',
    integration_note: NETWORK_OFF,
    description: `${id} tavsifi`,
    license: null,
    homepage_url: null,
    attribution: null,
    datasets: [],
    file_kinds: [],
    files_ingested: 1,
    files_rejected: 0,
    last_run: null,
    freshness: {
      source_id: id,
      expected_cadence: 'P1D',
      status: 'stale',
      last_received_at: null,
      last_success_at: null,
      data_coverage_end: '2026-10-16',
      age_days: 47,
      note: 'Oxirgi kuzatuv 2026-10-16.',
    },
    network_enabled: false,
    ...over,
  }
}

export const SOURCES: SourceOut[] = [
  source('cbu_rates', {
    name: 'MB rasmiy kursi',
    homepage_url: 'https://cbu.uz/uz/arkhiv-kursov-valyut/',
    attribution: 'cbu.uz',
    last_run: { id: 'run-1', status: 'succeeded', mode: 'full', started_at: '2026-12-02T10:00:00Z', finished_at: '2026-12-02T10:00:01Z' },
  }),
  source('uzex_monitoring', { name: 'uzex.uz narx darajalari', attribution: 'www.uzex.uz', homepage_url: 'https://www.uzex.uz/' }),
  source('soliq_fiscal', {
    name: 'Soliq: fiskal cheklar',
    kind: 'authorized_api',
    provenance: 'observed_authorized',
    adapter: 'none',
    integration_state: 'awaiting_authorization',
    integration_note: 'Integratsiya yo‘q: ruxsat etilgan Soliq ma’lumoti mavjud emas (GAPS 01.F7, 01.D6).',
    files_ingested: 0,
    freshness: {
      source_id: 'soliq_fiscal',
      expected_cadence: 'P1D',
      status: 'never',
      last_received_at: null,
      last_success_at: null,
      data_coverage_end: null,
      age_days: null,
      note: 'Joriy snapshotda bu manbadan kuzatuv yo‘q.',
    },
  }),
]

export const DATASETS: DatasetInventoryOut[] = [
  {
    dataset_id: 'uzex_monitoring',
    source_id: 'uzex_monitoring',
    label: 'uzex.uz narx darajalari',
    data_class: 'observed_public',
    observation_kind: 'exchange_price_range',
    coverage_start: '2026-09-21',
    coverage_end: '2026-10-16',
    rows: 58,
    notes: ['Kunlik minimal va maksimal narx; bitim darajasidagi ma’lumot emas.'],
    calendar: { calendar_id: 'cal-1', basis: 'weekday_rule', days: 26, trading_days: 20 },
    // the synthetic monitoring fixture (server/tests/sources/fixtures/README.md), not a real export
    files: [{ file_id: 'f-1', name: 'uzex-synthetic-monitoring.csv', sha256: '47966262ade4' + '0'.repeat(52), bytes: 10542, rows: 58, origin_ref: null }],
    snapshot_id: 'snp_test',
  },
]

export const QUALITY: DatasetQualityOut = {
  dataset_id: 'uzex_monitoring',
  data_class: 'observed_public',
  snapshot_id: 'snp_test',
  rules: [
    { rule_id: 'R-01', title: 'Minimal narx maksimaldan katta', classification: 'A', severity: 'error', excludes: true, violations: 2, note: null },
    { rule_id: 'R-02', title: 'Sana savdo kunida emas', classification: 'C', severity: 'warning', excludes: false, violations: 0, note: null },
  ],
  reliability_states: { accepted: 506, quarantined: 2 },
  decisions: {},
  missing_published_values: 3,
  unmapped_series: 0,
  profiles: [],
}

export const RUNS: Page<IngestionRunOut> = {
  items: [
    {
      id: 'run-1',
      source_id: 'cbu_rates',
      status: 'succeeded',
      mode: 'full',
      file_ids: ['f-2'],
      stats: { read: 1765, accepted: 1764, rejected: 1, duplicates: 0 },
      drift: { missing: [], unexpected: ['CcyNm_XX'], reordered: false },
      error: null,
      error_count: 1,
      job_id: null,
      triggered_by: null,
      started_at: '2026-12-02T10:00:00Z',
      finished_at: '2026-12-02T10:00:01Z',
    },
  ],
  total: 30,
  limit: 25,
  offset: 25,
}

export const RUN: IngestionRunDetail = {
  ...RUNS.items[0],
  files: [
    {
      id: 'f-2',
      source_id: 'cbu_rates',
      original_name: 'usd-iyul-2024.csv',
      sha256: 'ab'.repeat(32),
      bytes: 120,
      origin: 'registered_path',
      origin_ref: 'data/reference/usd-iyul-2024.csv',
      file_kind: 'cbu_csv',
      data_class: null,
      received_at: '2026-12-02T10:00:00Z',
      status: 'ingested',
      row_count: 1765,
      columns: ['Date', 'Rate'],
    },
  ],
  errors: [{ file_id: 'f-2', record_ref: '17', code: 'bad_number', message: 'Kurs son emas', excerpt: '12 0O2' }],
  errors_truncated: false,
  mapping: { file_kind: 'cbu_csv', version: 1, status: 'active', expected_columns: ['Date', 'Rate'] },
}

// PQ-3386 and its two stored editions as data/reference/regulatory/manifest.json records them (hashes shortened)
export const DOCUMENTS: DocumentOut[] = [
  {
    slug: 'pq-3386',
    title: 'PQ-3386-son qaror',
    doc_type: 'presidential_resolution',
    number: 'PQ-3386',
    adopted_on: '2017-11-14',
    issuer: 'Oʻzbekiston Respublikasi Prezidenti',
    url: 'https://lex.uz/uz/docs/3409608',
    versions: [
      { id: 'v-2', edition_date: '2024-12-28', retrieved_at: '2026-12-02T08:17:59Z', url: 'https://lex.uz/uz/docs/3409608', sha256: '7f2f8c6ff77a' + '0'.repeat(52), status: 'current', amendments: [] },
      { id: 'v-1', edition_date: '2024-09-11', retrieved_at: '2026-12-02T08:18:02Z', url: 'https://lex.uz/uz/docs/3409608?ONDATE=11.09.2024%2000', sha256: '4a6ffe531652' + '0'.repeat(52), status: 'superseded', amendments: [] }
    ],
  },
]

export const PARAMETERS: ParameterSetOut = {
  id: null,
  name: 'Boshlang‘ich ro‘yxat',
  version: null,
  status: 'defaults',
  registry_version: 'sim-params.v1',
  calibration_run_id: null,
  parameters: [
    { name: 'fx_initial_level', scope: 'external', value: 12700, unit: 'so‘m/USD', identifiability: 'scenario_assumption', source: 'Boshlang‘ich qiymat', method: 'assumption', calibration_date: null },
    { name: 'fx_vol_daily_pct', scope: 'external', value: 0.25, unit: '%/kun', identifiability: 'scenario_assumption', source: 'Boshlang‘ich qiymat', method: 'assumption', calibration_date: null },
  ],
  counts: { scenario_assumption: 2 },
  data_class: 'estimated_parameters',
  note_uz: 'Faol kalibrlangan to‘plam yo‘q.',
}

export const CALIBRATIONS: Page<CalibrationRunOut> = { items: [], total: 0, limit: 20, offset: 0 }

export const SNAPSHOTS: SnapshotOut[] = [
  {
    id: 'snp_test',
    status: 'ready',
    is_current: true,
    contract_version: '2.3.0',
    code_version: 'test',
    created_at: '2026-12-02T10:00:14Z',
    finished_at: '2026-12-02T10:00:30Z',
    bytes: 315_109_376,
    seconds: 16.16,
    tables: { 'obs.price_observations': 58 },
    datasets: [{ dataset_id: 'uzex_monitoring' }],
    error: null,
    created_by: null,
    job_id: null,
  },
]
