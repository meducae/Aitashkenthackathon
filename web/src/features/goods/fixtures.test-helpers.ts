/** Contract-shaped test fixtures for the essential goods screens (tests only). */
import type {
  AnalyticResult,
  DocumentOut,
  EntryOut,
  ObservationDatasetOut,
  ReferenceRateOut,
  RegistryOut,
  RequirementOut,
} from './model'

export const REGISTRIES: RegistryOut[] = [
  {
    id: 'exchange_listed',
    name_uz: 'Birja savdolari orqali sotiladigan tovarlar',
    description_uz: 'Monopoliyalar birja orqali sotadigan tovarlar ro‘yxati.',
    document_slug: 'pq-3386',
    entries_in_force: 3,
  },
  {
    id: 'essential_goods',
    name_uz: 'Ijtimoiy ahamiyatga ega mahsulotlar',
    description_uz: 'Ijtimoiy ahamiyatga ega mahsulotlar ro‘yxati.',
    document_slug: 'vmq-716',
    entries_in_force: 1,
  },
]

export function entry(over: Partial<EntryOut> = {}): EntryOut {
  return {
    id: 'el-2',
    registry_id: 'exchange_listed',
    position: '2',
    official_name: 'Шакар',
    name_uz: 'Shakar',
    name_uzc: 'Шакар',
    name_ru: 'Сахар',
    classification_code: '1701',
    applicability: 'wholesale',
    units: ['tonna'],
    footnotes: [],
    status: 'verified_from_source',
    effective_from: '2017-11-14',
    effective_to: null,
    document_slug: 'pq-3386',
    edition_date: '2024-12-28',
    product_ids: ['sugar'],
    coverage: [
      { dataset_id: 'uzex_sugar', data_class: 'observed_public', label: 'uzex.uz shakar' },
      { dataset_id: 'uzex_registry_sample', data_class: 'synthetic_evaluation', label: 'Tashkilotchi namunasi' },
    ],
    ...over,
  }
}

export const ENTRIES: EntryOut[] = [
  entry(),
  entry({ id: 'el-10', position: '10', name_uz: 'G‘alla', official_name: 'Ғалла', classification_code: '1001', coverage: [] }),
  entry({ id: 'el-1', position: '1', name_uz: null, official_name: 'Цемент', classification_code: null, coverage: [] }),
]

export const DOCUMENTS: DocumentOut[] = [
  {
    slug: 'pq-3386',
    title: 'Birja savdolarini yanada rivojlantirish chora-tadbirlari to‘g‘risida',
    doc_type: 'Prezident qarori',
    number: 'PQ-3386',
    adopted_on: '2017-11-14',
    issuer: 'O‘zbekiston Respublikasi Prezidenti',
    url: 'https://lex.uz/uz/docs/3409608',
    versions: [
      { id: 'v2', edition_date: '2024-12-28', retrieved_at: '2026-12-02T08:00:00Z', url: 'https://lex.uz/uz/docs/3409608', sha256: 'b'.repeat(64), status: 'current', amendments: [{ published_on: '2024-12-28', registry_ref: 'lex.uz' }] },
      { id: 'v1', edition_date: '2024-09-11', retrieved_at: '2026-12-01T08:00:00Z', url: 'https://lex.uz/uz/docs/3409608', sha256: 'c'.repeat(64), status: 'superseded', amendments: [] },
    ],
  },
  {
    slug: 'vmq-716',
    title: 'Ijtimoiy ahamiyatga ega mahsulotlar narxlari monitoringi to‘g‘risida',
    doc_type: 'Vazirlar Mahkamasi qarori',
    number: '716',
    adopted_on: '2022-12-19',
    issuer: 'Vazirlar Mahkamasi',
    url: 'https://lex.uz/uz/mact/-6321693',
    versions: [],
  },
]

export const REQUIREMENTS: RequirementOut[] = [
  {
    code: 'sharp_price_swing_30d',
    clause: 'Nizom, 3-band',
    description_uz: '30 kungacha davrda narx o‘sishi asosiy stavkadan kam bo‘lmasa.',
    parameters: { window_days: 30, comparison: '>=', threshold: 'cbu_base_rate', threshold_rate_id: 'cbu_base_rate', registry_id: 'essential_goods', definition_verbatim: 'narxlarning keskin o‘zgarishi' },
    status: 'verified_from_source',
    document_slug: 'vmq-716',
  },
]

export const RATES: ReferenceRateOut[] = [
  { rate_id: 'cbu_base_rate', value: '13.5', effective_from: '2025-03-14', effective_to: null, source_url: 'https://cbu.uz/uz/monetary-policy/refinancing-rate/', retrieved_at: '2026-12-02T08:00:00Z', sha256: null },
  { rate_id: 'cbu_base_rate', value: '14', effective_from: '2024-07-25', effective_to: '2025-03-13', source_url: 'https://cbu.uz/uz/monetary-policy/refinancing-rate/', retrieved_at: '2026-12-02T08:00:00Z', sha256: null },
]

export function dataset(over: Partial<ObservationDatasetOut> = {}): ObservationDatasetOut {
  return {
    dataset_id: 'uzex_sugar',
    label: 'uzex.uz shakar savdolari',
    data_class: 'observed_public',
    market_type: 'exchange',
    entity_level: 'seller',
    geography: 'national',
    freq: 'day',
    product_keys: [{ product_key: 'sugar', label: 'Shakar', spec_label: 'TS-2' }],
    price_types: [
      { price_type: 'range_min', label_uz: 'Minimal narx', primary: true },
      { price_type: 'range_max', label_uz: 'Maksimal narx', primary: false },
    ],
    price_unit_label: 'so‘m/t',
    coverage_start: '2024-01-02',
    coverage_end: '2024-03-11',
    source_url: 'https://www.uzex.uz',
    ...over,
  }
}

export function seriesResult(over: Partial<AnalyticResult> = {}): AnalyticResult {
  return {
    kind: 'observation_series',
    title_uz: 'Shakar · minimal narx',
    context: { dataset_id: 'uzex_sugar', dataset_label: 'uzex.uz shakar savdolari', provenance: 'observed_public' },
    params: {},
    eligibility: { eligible: true },
    tables: [
      {
        name: 'series',
        title_uz: 'Narx qatori',
        columns: [
          { name: 'period', type: 'date', role: 'dimension', label_uz: 'Sana' },
          { name: 'value', type: 'decimal', role: 'measure', label_uz: 'Mediana narx', unit: 'so‘m/t' },
          { name: 'observations', type: 'integer', role: 'measure', label_uz: 'Kuzatuvlar' },
        ],
        rows: [
          ['2024-01-02', '9000000', 4],
          ['2024-01-03', '9050000', 5],
        ],
        row_count: 2,
      },
    ],
    facts: [{ name: 'entities', label_uz: 'Sotuvchilar', value: 5 }],
    method: { method_id: 'observed_median', version: 'v1', description_uz: 'Kunlik mediana, sotuvchilar soni ko‘rsatiladi.' },
    computed_at: '2026-12-02T08:00:00Z',
    ...over,
  }
}
