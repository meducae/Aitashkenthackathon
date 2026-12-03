/**
 * Presentation model of the regulatory registries (contracts/regulatory.py). Entries, counts and dates come from the
 * API, which parses them from the stored legal text; this module only labels, filters and orders them.
 */
import type {
  AnalyticResult,
  DocumentOut,
  DocumentVersionOut,
  EntryCoverage,
  EntryOut,
  ObservationDatasetOut,
  ObservationSeriesRequest,
  ReferenceRateOut,
  RegistryOut,
  RequirementOut,
} from '../../api/generated/contracts'
import type { BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import { formatDate } from '../../lib/format'
import { OBSERVED_FAMILY, type DataClass } from '../shared/dataClass'

export type {
  AnalyticResult,
  DocumentOut,
  DocumentVersionOut,
  EntryCoverage,
  EntryOut,
  ObservationDatasetOut,
  ObservationSeriesRequest,
  ReferenceRateOut,
  RegistryOut,
  RequirementOut,
}
export type RegistryId = RegistryOut['id']
export type EntryStatus = EntryOut['status']

const REGISTRY_IDS: readonly RegistryId[] = ['exchange_listed', 'essential_goods']

export const ENTRY_STATUS: Record<EntryStatus, { label: string; tone: BadgeTone; icon: IconName; hint: string }> = {
  verified_from_source: {
    label: 'Hujjat matnidan',
    tone: 'success',
    icon: 'verified',
    hint: 'Pozitsiya saqlangan huquqiy hujjat matnidan olingan.',
  },
  team_list_unverified: {
    label: 'Tasdiqlanmagan',
    tone: 'warning',
    icon: 'question',
    hint: 'Jamoa ro‘yxatidan; hujjat matni bilan hali solishtirilmagan.',
  },
  expired: { label: 'Muddati tugagan', tone: 'neutral', icon: 'hourglass', hint: 'Amal qilish muddati tugagan.' },
  superseded: { label: 'Almashtirilgan', tone: 'neutral', icon: 'history', hint: 'Hujjatning keyingi tahririda almashtirilgan.' },
}

export const APPLICABILITY: Record<EntryOut['applicability'], string> = {
  wholesale: 'Ulgurji',
  retail: 'Chakana',
  both: 'Ulgurji va chakana',
}

export interface GoodsParams {
  registry: RegistryId | null
  /** Entries in force on this date (ISO); null means today on the server. */
  asOf: string | null
  q: string
  /** Only entries that a dataset of the current snapshot covers (in the active mode). */
  covered: boolean
  /** Synthetic evaluation mode: coverage by the organizer sample instead of observed datasets. */
  synthetic: boolean
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const MAX_QUERY = 100

export function parseGoodsParams(params: URLSearchParams): GoodsParams {
  const registry = params.get('registry')
  const asOf = params.get('as_of')
  return {
    registry: REGISTRY_IDS.includes(registry as RegistryId) ? (registry as RegistryId) : null,
    asOf: asOf && ISO_DATE.test(asOf) ? asOf : null,
    q: (params.get('q') ?? '').slice(0, MAX_QUERY),
    covered: params.get('covered') === '1',
    synthetic: params.get('eval') === '1',
  }
}

export function toGoodsParams(p: GoodsParams): URLSearchParams {
  const out = new URLSearchParams()
  if (p.registry) out.set('registry', p.registry)
  if (p.asOf) out.set('as_of', p.asOf)
  if (p.q.trim()) out.set('q', p.q)
  if (p.covered) out.set('covered', '1')
  if (p.synthetic) out.set('eval', '1')
  return out
}

/** The entry's Uzbek Latin name when the text has one, else its official name as written in the act. */
export function entryName(entry: EntryOut): string {
  return entry.name_uz?.trim() || entry.official_name
}

/** Lower case with every apostrophe form (‘ ’ ʻ ʼ ` ') folded to one, so "g‘alla" matches "g'alla". */
function fold(text: string): string {
  return text.toLocaleLowerCase('uz').replace(/[‘’ʻʼ`']/g, "'")
}

export function matchesSearch(entry: EntryOut, query: string): boolean {
  const q = fold(query.trim())
  if (!q) return true
  return [entry.position, entry.official_name, entry.name_uz, entry.name_uzc, entry.name_ru, entry.classification_code]
    .filter((v): v is string => Boolean(v))
    .some((v) => fold(v).includes(q))
}

/**
 * The entry's coverage in the active mode: observed classes normally, the synthetic evaluation sample only in its own
 * mode. Classes are never shown together.
 */
export function visibleCoverage(entry: Pick<EntryOut, 'coverage'>, synthetic: boolean): EntryCoverage[] {
  return entry.coverage.filter((c) => shownInMode(c.data_class, synthetic))
}

/** Observed classes normally; the synthetic evaluation sample only in its own mode; estimates and simulations never. */
export function shownInMode(dataClass: EntryCoverage['data_class'], synthetic: boolean): boolean {
  return synthetic ? dataClass === 'synthetic_evaluation' : OBSERVED_FAMILY.has(dataClass as DataClass)
}

/** Entries filtered by the URL state, in the act's position order ("2" before "10", "2.1" after "2"). */
export function visibleEntries(entries: readonly EntryOut[], p: Pick<GoodsParams, 'q' | 'covered' | 'synthetic'>): EntryOut[] {
  return entries
    .filter((e) => matchesSearch(e, p.q) && (!p.covered || visibleCoverage(e, p.synthetic).length > 0))
    .sort((a, b) => a.position.localeCompare(b.position, 'uz', { numeric: true }))
}

/** Today's date in the browser's calendar, as ISO (the server reads "as of" as a calendar date). */
export function todayIso(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

export function effectivePeriod(entry: Pick<EntryOut, 'effective_from' | 'effective_to'>): string {
  const { effective_from: from, effective_to: to } = entry
  if (from && to) return `${formatDate(from)} – ${formatDate(to)}`
  if (from) return `${formatDate(from)} dan`
  if (to) return `${formatDate(to)} gacha`
  return 'Hujjat amalda bo‘lgan davr'
}

/** The newest edition date among the entries (each entry records the edition it was parsed from). */
export function latestEdition(entries: readonly EntryOut[]): string | null {
  return entries.reduce<string | null>((max, e) => (e.edition_date && (!max || e.edition_date > max) ? e.edition_date : max), null)
}

/** Path of an entry's page, keeping the date the registry was read on and the mode. */
export function entryHref(entry: Pick<EntryOut, 'id'>, p: Pick<GoodsParams, 'asOf' | 'synthetic'>): string {
  const qs = new URLSearchParams()
  if (p.asOf) qs.set('as_of', p.asOf)
  if (p.synthetic) qs.set('eval', '1')
  const query = qs.toString()
  return `/tovarlar/${encodeURIComponent(entry.id)}${query ? `?${query}` : ''}`
}

/** The document's version in force (status current), else the newest retrieved. */
export function currentVersion(doc: Pick<DocumentOut, 'versions'>): DocumentVersionOut | undefined {
  return (
    doc.versions.find((v) => v.status === 'current') ??
    [...doc.versions].sort((a, b) => b.retrieved_at.localeCompare(a.retrieved_at))[0]
  )
}

/** The reference rate in force on `date` (ISO), from published effective periods. */
export function rateOn(rates: readonly ReferenceRateOut[], date: string): ReferenceRateOut | undefined {
  return rates
    .filter((r) => r.effective_from <= date && (!r.effective_to || r.effective_to >= date))
    .sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0]
}

export const REQUIREMENT_STATUS: Record<RequirementOut['status'], { label: string; tone: BadgeTone; icon: IconName }> = {
  verified_from_source: { label: 'Hujjat matnidan', tone: 'success', icon: 'verified' },
  interpretation_needs_review: { label: 'Talqin tekshirilishi kerak', tone: 'warning', icon: 'question' },
}

export type MarketSide = 'wholesale' | 'retail'

/** Exchange and wholesale series go on the wholesale side; retail on its own. They are drawn apart, never averaged. */
export function marketSide(dataset: Pick<ObservationDatasetOut, 'market_type'>): MarketSide {
  return dataset.market_type === 'retail' ? 'retail' : 'wholesale'
}

export const MARKET_TYPE: Record<ObservationDatasetOut['market_type'], string> = {
  exchange: 'Birja',
  wholesale: 'Ulgurji',
  retail: 'Chakana',
}
export const GEOGRAPHY: Record<NonNullable<ObservationDatasetOut['geography']>, string> = {
  national: 'Respublika',
  region: 'Viloyatlar',
  city: 'Shaharlar',
  district: 'Tumanlar',
}
/** A dataset's geographic level as text. The server sends null when no level is known (an upload naming no region). */
export function geographyLabel(geography: ObservationDatasetOut['geography']): string {
  return geography ? GEOGRAPHY[geography] : 'Hudud darajasi ko‘rsatilmagan'
}
export const FREQ: Record<ObservationDatasetOut['freq'], string> = { day: 'Kunlik', week: 'Haftalik', month: 'Oylik' }
export const ENTITY_LEVEL: Record<ObservationDatasetOut['entity_level'], string> = {
  seller: 'Sotuvchilar bo‘yicha (mahsulot darajasida mediana)',
  product: 'Mahsulot darajasida (agregat yoki kotirovka)',
}

/** One series request per (dataset, product key, price type), at the dataset's own frequency. */
export function seriesRequest(datasetId: string, productKey: string, priceType: string): ObservationSeriesRequest {
  return { dataset_id: datasetId, product_key: productKey, price_type: priceType }
}

export function primaryPriceType(dataset: Pick<ObservationDatasetOut, 'price_types'>): string | undefined {
  return (dataset.price_types.find((p) => p.primary) ?? dataset.price_types[0])?.price_type
}

export { seriesChart } from '../shared/seriesChart'

/**
 * The unit of an observed series: its price column's unit once the series is loaded ("birlik ko‘rsatilmagan" when
 * the source states none). Before that, the dataset's label when all its keys share one; otherwise undefined (not
 * known yet, so nothing is claimed).
 */
export function seriesUnit(result: AnalyticResult | undefined, datasetUnit: string | null): string | undefined {
  const table = result?.tables?.find((t) => t.name === 'series') ?? result?.tables?.[0]
  if (table) {
    const price = table.columns.find((c) => c.role === 'measure' && (c.type === 'decimal' || c.type === 'number'))
    if (price) return price.unit ?? 'birlik ko‘rsatilmagan'
  }
  return datasetUnit ?? undefined
}

/** A short source name from a dataset label: its domain ("narx.stat.uz"), else the part before a colon or dash ("SIAT"). */
export function sourceName(label: string): string {
  const domain = /^((?:[a-z0-9-]+\.)+[a-z]{2,})(?=[\s:]|$)/i.exec(label)
  if (domain) return domain[1].toLowerCase()
  const head = label.split(/\s*[:—–]\s*/)[0].trim()
  return head.length > 0 && head.length <= 24 ? head : label
}

/** Decision 54: every surface showing uzex.uz data links to www.uzex.uz, as the site's terms require. */
export const UZEX_URL = 'https://www.uzex.uz'

/** Whether coverage shows observed uzex.uz data (the organizer's synthetic sample is not uzex.uz's and gets no link). */
export function showsUzex(items: readonly EntryCoverage[]): boolean {
  return items.some((c) => c.data_class !== 'synthetic_evaluation' && sourceName(c.label) === 'uzex.uz')
}

/** One coverage tag: a source within one data class, with the full names of its datasets. */
export interface CoverageTag {
  source: string
  dataClass: string
  labels: string[]
}

/** Coverage grouped into tags by source and class, in first-seen order; two classes never share a tag. */
export function coverageTags(items: readonly EntryCoverage[]): CoverageTag[] {
  const tags = new Map<string, CoverageTag>()
  for (const c of items) {
    const source = sourceName(c.label)
    const key = `${source}\u0000${c.data_class}`
    const tag = tags.get(key) ?? { source, dataClass: c.data_class, labels: [] }
    tag.labels.push(c.label)
    tags.set(key, tag)
  }
  return [...tags.values()]
}
