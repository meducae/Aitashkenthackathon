/**
 * Test fixtures of the district workspace.
 *
 * - District observations: the shape of `GET /geographic-markets/observations` (session dna, cd20a85; columns in its
 *   order). Every published text, line number, file name, byte count and sha256 is read from the user's narx.stat.uz
 *   files (narxtahlil-2026-11-{11,18,25}.csv, sugar = mahsulot_kodi 174, birlik kg; see docs/design/NARX-NAZORATI.md
 *   §1). The snapshot-unit values are those texts × 1000 (so‘m/kg → so‘m/t). The product key hash, observation ids,
 *   file ids and run ids are placeholders: the narxstat_weekly build is not merged yet.
 * - Datasets siat_3780 and narxtahlil_districts and the SIAT series: recorded from the local stack on 2026-12-02.
 */
import type { AnalyticResult, ObservationDatasetOut } from '../../api/generated/contracts'
import type { LineageOut } from '../shared/sourcesApi'

export const NARXSTAT_KEY = 'sugar~0c1d2e3f'

/**
 * Shaped like the real `/observations/datasets?product_id=sugar` entry on snp_20261202T153817_b0302f: one dataset, two
 * price types, the primary one the region level (average_market); the district rows are district_average.
 */
export const NARXSTAT: ObservationDatasetOut = {
  dataset_id: 'narxstat_weekly',
  label: 'narx.stat.uz: tumanlar bo‘yicha haftalik o‘rtacha narxlar',
  data_class: 'aggregated_observations',
  market_type: 'retail',
  entity_level: 'product',
  geography: 'national',
  freq: 'week',
  product_keys: [{ product_key: NARXSTAT_KEY, label: 'Shakar · Shakar (kg)', spec_label: 'Shakar (kg)' }],
  price_types: [
    { price_type: 'average_market', label_uz: 'O‘rtacha bozor narxi', primary: true, geography: 'region' },
    { price_type: 'district_average', label_uz: 'Tuman o‘rtacha narxi', primary: false, geography: 'district' },
  ],
  price_unit_label: 'so‘m/t',
  coverage_start: '2026-10-05',
  coverage_end: '2026-11-23',
  source_url: 'https://narx.stat.uz/',
}

/** Recorded. Quarantined: the workspace must never read it. */
export const NARXTAHLIL: ObservationDatasetOut = {
  dataset_id: 'narxtahlil_districts',
  label: 'narxtahlil.uz: tuman o‘rtacha narxlari (haftalik)',
  data_class: 'aggregated_observations',
  market_type: 'retail',
  entity_level: 'product',
  geography: 'district',
  freq: 'week',
  product_keys: [{ product_key: 'sugar~72c5b40d', label: 'Shakar · Shakar (Шакар)', spec_label: 'Shakar (Шакар)' }],
  price_types: [{ price_type: 'district_average', label_uz: 'Tuman o‘rtacha narxi', primary: true }],
  price_unit_label: null,
  coverage_start: '2026-11-09',
  coverage_end: '2026-11-23',
  source_url: 'https://www.narxtahlil.uz/',
}

/** Recorded. */
export const SIAT: ObservationDatasetOut = {
  dataset_id: 'siat_3780',
  label: 'SIAT: Toshkent bozorlaridagi o‘rtacha narxlar (oylik)',
  data_class: 'aggregated_observations',
  market_type: 'retail',
  entity_level: 'product',
  geography: 'city',
  freq: 'month',
  product_keys: [{ product_key: 'sugar~62e875a1', label: 'Shakar · Shakar', spec_label: 'Shakar' }],
  price_types: [{ price_type: 'average_market', label_uz: 'O‘rtacha bozor narxi', primary: true }],
  price_unit_label: 'birliklar har xil: har bir qator o‘z birligida',
  coverage_start: '2013-01-01',
  coverage_end: '2026-10-01',
  source_url: 'https://siat.stat.uz/data/3780/',
}

export function result(over: Partial<AnalyticResult>): AnalyticResult {
  return {
    kind: 'observations.series',
    title_uz: '',
    context: { dataset_id: '', dataset_label: '', provenance: 'aggregated_observations' },
    params: {},
    eligibility: { eligible: true },
    tables: [],
    facts: [],
    method: { method_id: 'test', version: '1', description_uz: '' },
    computed_at: '2026-12-02T08:00:00Z',
    ...over,
  }
}

/** Recorded (GET /observations/series?dataset_id=siat_3780&product_key=sugar~62e875a1&price_type=average_market). */
export const SIAT_SERIES = result({
  kind: 'observations.series',
  context: { dataset_id: 'siat_3780', dataset_label: SIAT.label, provenance: 'aggregated_observations' },
  tables: [
    {
      name: 'series',
      title_uz: 'Shakar · Shakar: O‘rtacha bozor narxi',
      columns: [
        { name: 'period', type: 'date', role: 'dimension', label_uz: 'Davr', unit: null },
        { name: 'value', type: 'decimal', role: 'measure', label_uz: 'O‘rtacha bozor narxi', unit: 'so‘m/t' },
        { name: 'observations', type: 'integer', role: 'measure', label_uz: 'Kuzatuvlar', unit: 'kuzatuv' },
        { name: 'entities', type: 'integer', role: 'measure', label_uz: 'Subyektlar', unit: 'subyekt' },
      ],
      rows: [
        ['2026-05-01', '13386000', 1, 1],
        ['2026-06-01', '13481000', 1, 1],
        ['2026-07-01', '13283000', 1, 1],
        ['2026-08-01', '13207000', 1, 1],
        ['2026-09-01', '12909000', 1, 1],
        ['2026-10-01', '12211000', 1, 1],
      ],
      row_count: 6,
    },
  ],
})

interface SourceFile {
  day: string
  period: string
  name: string
  sha256: string
  bytes: number
  rows: number
}

export const FILES: Record<string, SourceFile> = {
  '2026-11-09': {
    day: '2026-11-11',
    period: '2026-11-09',
    name: 'narxtahlil-2026-11-11.csv',
    sha256: '6b814ec2fbefc63c87cd2da0bd8400cb90b9956e77f5e0c4ac749e6d57acf5c2',
    bytes: 749086,
    rows: 6907,
  },
  '2026-11-16': {
    day: '2026-11-18',
    period: '2026-11-16',
    name: 'narxtahlil-2026-11-18.csv',
    sha256: '943c22bc6791072d52c83efddac4181b9e571dfa9ad04dafa299ddfe0d26ee5d',
    bytes: 746376,
    rows: 6898,
  },
  '2026-11-23': {
    day: '2026-11-25',
    period: '2026-11-23',
    name: 'narxtahlil-2026-11-25.csv',
    sha256: '6da1e8441ca08dd54f17ed24cf755c02c8b3a2231aa8b01e141ee4cfd70372d1',
    bytes: 745757,
    rows: 6891,
  },
}

interface SourceRow {
  soato: string
  hudud: string
  period: string
  line: number
  text: string
}

/** The sugar rows of three districts in the three files (line = the file's own line, header = 1). */
export const SOURCE_ROWS: SourceRow[] = [
  { soato: '1726290', hudud: 'Yashnobod tumani', period: '2026-11-09', line: 4527, text: '13000' },
  { soato: '1726290', hudud: 'Yashnobod tumani', period: '2026-11-16', line: 4522, text: '13000' },
  { soato: '1726290', hudud: 'Yashnobod tumani', period: '2026-11-23', line: 4515, text: '12916.666666666666' },
  { soato: '1726273', hudud: 'Mirobod tumani', period: '2026-11-09', line: 4522, text: '11966.666666666666' },
  { soato: '1726273', hudud: 'Mirobod tumani', period: '2026-11-16', line: 4517, text: '12250' },
  { soato: '1726273', hudud: 'Mirobod tumani', period: '2026-11-23', line: 4510, text: '12250' },
  { soato: '1726294', hudud: 'Chilonzor tumani', period: '2026-11-09', line: 4528, text: '12600' },
  { soato: '1726294', hudud: 'Chilonzor tumani', period: '2026-11-16', line: 4523, text: '12400' },
  { soato: '1726294', hudud: 'Chilonzor tumani', period: '2026-11-23', line: 4516, text: '12400' },
]

/** Two Andijon districts' sugar rows in the same three files (snapshot snp_20261202T211902_36c47d, ref lines). */
export const ANDIJON_ROWS: SourceRow[] = [
  { soato: '1703202', hudud: 'Oltinko‘l tumani', period: '2026-11-09', line: 4396, text: '12700' },
  { soato: '1703202', hudud: 'Oltinko‘l tumani', period: '2026-11-16', line: 4391, text: '12700' },
  { soato: '1703202', hudud: 'Oltinko‘l tumani', period: '2026-11-23', line: 4384, text: '12700' },
  { soato: '1703206', hudud: 'Baliqchi tumani', period: '2026-11-09', line: 4398, text: '12600' },
  { soato: '1703206', hudud: 'Baliqchi tumani', period: '2026-11-16', line: 4393, text: '12600' },
  { soato: '1703206', hudud: 'Baliqchi tumani', period: '2026-11-23', line: 4386, text: '11800' },
]

/** Jizzax shahri, a district-level city without an OSM boundary (listed, never drawn), in the same three files. */
export const JIZZAX_ROWS: SourceRow[] = [
  { soato: '1708401', hudud: 'Jizzax shahri', period: '2026-11-09', line: 4436, text: '12500' },
  { soato: '1708401', hudud: 'Jizzax shahri', period: '2026-11-16', line: 4431, text: '12545.454545454542' },
  { soato: '1708401', hudud: 'Jizzax shahri', period: '2026-11-23', line: 4424, text: '12272.727272727272' },
]

/**
 * The stat agency's own sugar row of each region (daraja = viloyat) in the files of 18.11 and 25.11, with its line
 * (snapshot snp_20261202T211902_36c47d): [region id, region, 18.11 text, line, 25.11 text, line].
 */
export const REGION_ROWS: [string, string, string, number, string, number][] = [
  ['andijon', 'Andijon viloyati', '12656.994047619048', 4390, '12569.494047619048', 4383],
  ['buxoro', 'Buxoro viloyati', '12280.073260073259', 4407, '12210.75702075702', 4400],
  ['jizzax', 'Jizzax viloyati', '12174.188311688311', 4421, '12118.344155844155', 4414],
  ['qashqadaryo', 'Qashqadaryo viloyati', '12176.767676767677', 4432, '12096.767676767677', 4425],
  ['navoiy', 'Navoiy viloyati', '12921.425395714285', 4448, '12784.282538571428', 4441],
  ['namangan', 'Namangan viloyati', '12674.791666666666', 4459, '12527.916666666666', 4452],
  ['samarqand', 'Samarqand viloyati', '12384.730113636364', 4472, '12284.506899350648', 4465],
  ['surxondaryo', 'Surxondaryo viloyati', '12321.888888888889', 4489, '12234.666666666666', 4482],
  ['sirdaryo', 'Sirdaryo viloyati', '11785.18772893773', 4505, '11734.82142857143', 4498],
  ['toshkent_shahri', 'Toshkent shahri', '12335.930735930737', 4512, '12419.264069264069', 4505],
  ['toshkent_viloyati', 'Toshkent viloyati', '11707.708333333334', 4524, '11697.291666666664', 4517],
  ['fargona', 'Farg‘ona viloyati', '12391.52882205514', 4541, '12358.370927318296', 4534],
  ['xorazm', 'Xorazm viloyati', '12008.484848484846', 4561, '11937.056277056277', 4554],
  ['qoraqalpogiston', 'Qoraqalpog‘iston Respublikasi', '12196.078431372547', 4573, '12137.254901960783', 4566],
]

export function observationId(row: Pick<SourceRow, 'soato' | 'period'>): string {
  // The real id form (snapshot snp_20261202T153817_b0302f): `1726290:174:2026-11-23:district_average`.
  return `${row.soato}:174:${row.period}:district_average`
}

/** Exact decimal subtraction of plain decimal texts, for fixture building only. */
function subtract(a: string, b: string): string {
  const scale = Math.max(a.split('.')[1]?.length ?? 0, b.split('.')[1]?.length ?? 0)
  const toInt = (t: string) => BigInt(t.replace('.', '') + '0'.repeat(scale - (t.split('.')[1]?.length ?? 0)))
  const d = toInt(a) - toInt(b)
  const neg = d < 0n
  const digits = (neg ? -d : d).toString().padStart(scale + 1, '0')
  const int = digits.slice(0, digits.length - scale)
  const frac = scale ? digits.slice(digits.length - scale).replace(/0+$/, '') : ''
  return `${neg ? '-' : ''}${int}${frac ? `.${frac}` : ''}`
}

/** so‘m/kg text → so‘m/t value: 13000 → "13000000"; 12916.666666666666 → "12916666.6667" (the build's 4 places). */
function toTonne(text: string): string {
  if (!text.includes('.')) return String(BigInt(text) * 1000n)
  return (Math.round(Number(text) * 1000 * 10_000) / 10_000).toFixed(4)
}

const COLUMNS: [string, string, string, string | null][] = [
  ['market_id', 'text', 'dimension', null],
  ['region_id', 'text', 'dimension', null],
  ['district', 'text', 'dimension', null],
  ['soato', 'text', 'dimension', null],
  ['period', 'date', 'dimension', null],
  ['source_date', 'date', 'dimension', null],
  ['value', 'decimal', 'measure', 'so‘m/t'],
  ['published_value', 'text', 'attribute', null],
  ['published_unit', 'text', 'attribute', null],
  ['previous_period', 'date', 'attribute', null],
  ['previous_source_date', 'date', 'attribute', null],
  ['previous_value', 'decimal', 'measure', 'so‘m/t'],
  ['previous_published_value', 'text', 'attribute', null],
  ['change', 'decimal', 'measure', 'so‘m/t'],
  ['published_change', 'decimal', 'measure', null],
  ['change_pct', 'number', 'measure', '%'],
  ['missing_periods', 'integer', 'measure', null],
  ['observation_id', 'text', 'attribute', null],
  ['previous_observation_id', 'text', 'attribute', null],
  ['source_column', 'text', 'attribute', null],
  ['source_sheet', 'text', 'attribute', null],
  ['source_url', 'text', 'attribute', null],
  ['source_file_id', 'text', 'attribute', null],
  ['source_line', 'integer', 'attribute', null],
]

export interface ObservationsOptions {
  /** Leave the soato column empty (the snapshot before contract 2.4.0): rows then join by name. */
  withoutSoato?: boolean
  rows?: SourceRow[]
  /** The server's id of the rows' region (default Toshkent shahri). */
  regionId?: string
}

export function observationsResult({ withoutSoato = false, rows = SOURCE_ROWS, regionId = 'toshkent_shahri' }: ObservationsOptions = {}): AnalyticResult {
  const ordered = [...rows].sort((a, b) => a.hudud.localeCompare(b.hudud) || a.period.localeCompare(b.period))
  const tableRows = ordered.map((r) => {
    const prev = ordered.filter((p) => p.soato === r.soato && p.period < r.period).at(-1) ?? null
    const file = FILES[r.period]
    const value = toTonne(r.text)
    const previousValue = prev ? toTonne(prev.text) : null
    const change = previousValue ? subtract(value, previousValue) : null
    return [
      `${regionId.replace(/_/g, '-')}.${r.hudud.split(' ')[0].toLowerCase()}`,
      regionId,
      r.hudud,
      withoutSoato ? null : r.soato,
      r.period,
      file.day,
      value,
      r.text,
      'so‘m/kg',
      prev?.period ?? null,
      prev ? FILES[prev.period].day : null,
      previousValue,
      prev?.text ?? null,
      change,
      prev ? subtract(r.text, prev.text) : null,
      change && previousValue ? Number(((Number(change) / Number(previousValue)) * 100).toFixed(4)) : null,
      prev ? 0 : null,
      observationId(r),
      prev ? observationId(prev) : null,
      null,
      null,
      null,
      `file-${file.day}`,
      r.line,
    ]
  })
  return result({
    kind: 'local_markets.district_observations',
    title_uz: 'Tumanlar bo‘yicha kuzatuvlar',
    context: { dataset_id: NARXSTAT.dataset_id, dataset_label: NARXSTAT.label, provenance: 'aggregated_observations' },
    tables: [
      {
        name: 'observations',
        title_uz: 'Tuman kuzatuvlari',
        columns: COLUMNS.map(([name, type, role, unit]) => ({ name, type, role, label_uz: name, unit }) as never),
        rows: tableRows,
        row_count: tableRows.length,
      },
    ],
    quality: {
      eligible_observations: tableRows.length,
      excluded_observations: 0,
      exclusion_reasons: {},
      coverage: {},
      limitations: ['Ma’muriy tuman chegarasi iqtisodiy bozor chegarasi emas.'],
      warnings: [],
    } as never,
  })
}

/** The region columns of those files' rows (`viloyat_saoto`, `viloyat`). */
const REGION_OF: Record<string, string> = { '1726': 'Toshkent shahri', '1703': 'Andijon viloyati', '1708': 'Jizzax viloyati' }

/** The stored row behind an observation (GET /sources/lineage), with the verbatim narx.stat.uz row. */
export function lineageOf(id: string): LineageOut | null {
  const row = [...SOURCE_ROWS, ...ANDIJON_ROWS, ...JIZZAX_ROWS].find((r) => observationId(r) === id)
  if (!row) return null
  const file = FILES[row.period]
  return {
    dataset_id: NARXSTAT.dataset_id,
    data_class: 'aggregated_observations',
    observation_id: id,
    table: 'obs.price_observations',
    obs_date: row.period,
    entity_label: row.hudud,
    product_key: NARXSTAT_KEY,
    price_type: 'district_average',
    value: toTonne(row.text),
    unit_label: 'so‘m/t',
    reliability_state: 'accepted',
    file: { file_id: `file-${file.day}`, name: file.name, sha256: file.sha256, bytes: file.bytes, rows: file.rows, origin_ref: null } as never,
    line: row.line,
    ingestion_runs: [],
    raw: {
      sana: file.day,
      mahsulot_kodi: '174',
      mahsulot: 'Shakar',
      birlik: 'kg',
      toifa: 'Qand-shakar',
      daraja: 'tuman',
      saoto: row.soato,
      hudud: row.hudud,
      viloyat_saoto: row.soato.slice(0, 4),
      viloyat: REGION_OF[row.soato.slice(0, 4)],
      narx_som: row.text,
    },
    snapshot_id: 'snp_test',
  }
}

const REGION_COLUMNS: [string, string, string, string | null][] = [
  ['region_id', 'string', 'identifier', null],
  ['region', 'string', 'dimension', null],
  ['value', 'decimal', 'measure', 'so‘m/t'],
  ['previous_value', 'decimal', 'measure', 'so‘m/t'],
  ['change', 'decimal', 'measure', 'so‘m/t'],
  ['change_pct', 'decimal', 'measure', '%'],
  ['observations', 'integer', 'measure', 'kuzatuv'],
  ['entities', 'integer', 'measure', 'subyekt'],
]
/** The columns asked of session data on 2026-12-03 (the region row's own text, unit and days). */
const PUBLISHED_COLUMNS: [string, string, string, string | null][] = [
  ['published_value', 'string', 'annotation', null],
  ['published_unit', 'string', 'annotation', null],
  ['source_day', 'date', 'dimension', null],
  ['previous_source_day', 'date', 'dimension', null],
  ['published_change', 'decimal', 'measure', null],
]

export interface RegionsOptions {
  /** Any day of the week asked for; null: the newest (25.11). Weeks other than 18.11 and 25.11 have no region rows. */
  period?: string | null
  /** With the published text, unit and days (session data's addition); without them, as the service answers today. */
  published?: boolean
}

/** `GET /observations/regions` for sugar, as session data's service builds it from the rows above. */
export function regionsResult({ period = null, published = false }: RegionsOptions = {}): AnalyticResult {
  const week = period === null || period === '2026-11-23' ? '2026-11-23' : period === '2026-11-16' ? '2026-11-16' : period
  // The lines document where each text stands; the service does not return them.
  const rows = REGION_ROWS.map(([regionId, label, before, , now]) => {
    const [text, previous] = week === '2026-11-23' ? [now, before] : week === '2026-11-16' ? [before, null] : [null, null]
    const value = text ? toTonne(text) : null
    const previousValue = previous ? toTonne(previous) : null
    const change = value && previousValue ? subtract(value, previousValue) : null
    const base = [
      regionId,
      label,
      value,
      previousValue,
      change,
      change && previousValue ? Number(((Number(change) / Number(previousValue)) * 100).toFixed(4)) : null,
      text ? 1 : 0,
      text ? 1 : 0,
    ]
    if (!published) return base
    return [...base, text, text ? 'so‘m/kg' : null, text ? FILES[week].day : null, previous ? FILES['2026-11-16'].day : null, text && previous ? subtract(text, previous) : null]
  })
  const columns = published ? [...REGION_COLUMNS, ...PUBLISHED_COLUMNS] : REGION_COLUMNS
  const withData = rows.filter((r) => r[2] !== null).length
  return result({
    kind: 'observations.regions',
    title_uz: 'Shakar: O‘rtacha bozor narxi, viloyatlar bo‘yicha',
    context: { dataset_id: NARXSTAT.dataset_id, dataset_label: NARXSTAT.label, provenance: 'aggregated_observations' },
    params: {
      dataset_id: NARXSTAT.dataset_id,
      product_key: NARXSTAT_KEY,
      price_type: 'average_market',
      period: week,
      previous_period: week === '2026-11-23' ? '2026-11-16' : null,
      freq: 'week',
      level: 'region',
    },
    tables: [
      {
        name: 'regions',
        title_uz: 'Shakar: O‘rtacha bozor narxi, viloyatlar bo‘yicha',
        columns: columns.map(([name, type, role, unit]) => ({ name, type, role, label_uz: name, unit }) as never),
        rows,
        row_count: rows.length,
      },
      // Every observed week of the series, whatever period was asked (as the service answers).
      {
        name: 'periods',
        title_uz: 'Kuzatilgan davrlar',
        columns: [
          { name: 'period', type: 'date', role: 'dimension', label_uz: 'Davr', unit: null },
          { name: 'source_day', type: 'date', role: 'attribute', label_uz: 'Manba sanasi', unit: null },
          { name: 'units_with_data', type: 'integer', role: 'measure', label_uz: 'Hududlar', unit: null },
        ] as never,
        rows: [
          ['2026-11-16', '2026-11-18', 14],
          ['2026-11-23', '2026-11-25', 14],
        ],
        row_count: 2,
      },
    ],
    quality: {
      eligible_observations: withData,
      excluded_observations: 0,
      exclusion_reasons: {},
      coverage: { units_with_data: withData, units: 14, level: 'region' },
      limitations: ['Qiymatlar manbaning hudud statistikasi (o‘rtacha narx), sotuvchi narxi emas; biz ularni qayta hisoblamaymiz.'],
      warnings: [],
    } as never,
  })
}
