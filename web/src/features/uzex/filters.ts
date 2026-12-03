/**
 * The /uzex filters live in the URL, so a view can be shared, reloaded and exported exactly as seen. Parsing is
 * defensive (a hand-edited URL falls back to defaults); serialising omits defaults to keep links short. The matrix
 * request and the Excel export are built from the same object, so the export always matches the applied filters.
 */
import { NON_OBSERVED } from '../shared/dataClass'
import type { MatrixRequest, MatrixRow, SurveillanceDataset } from './types'

export type EpisodeMode = NonNullable<MatrixRequest['mode']>
export type MatrixSort = NonNullable<MatrixRequest['sort']>
export type RegistryId = NonNullable<MatrixRequest['registry_id']>
export type CellView = 'both' | 'price' | 'change'

export interface MatrixFilters {
  dataset: string | null
  registry: RegistryId | null
  products: string[]
  entities: string[]
  priceType: string | null
  from: string | null
  to: string | null
  mode: EpisodeMode
  minMove: number
  sort: MatrixSort
  page: number
  /** Synthetic evaluation mode: synthetic datasets are listed only when it is on (directive README, decision 3). */
  synthetic: boolean
  view: CellView
}

export const PAGE_SIZE = 100
export const MAX_PRODUCTS = 20
export const MAX_ENTITIES = 200

export const EPISODE_MODES: readonly { id: EpisodeMode; label: string; description: string }[] = [
  { id: 'strict', label: 'Qat’iy', description: 'Har bir kuzatilgan savdo kunida narx oldingisidan yuqori.' },
  { id: 'non_decreasing', label: 'Kamaymaydigan', description: 'Narx tushmaydi; o‘zgarmagan kunlar epizodni uzmaydi.' },
  {
    id: 'flat_interrupted',
    label: 'Tekis uzilishli',
    description: 'O‘sishlar orasidagi qisqa tekis kunlar epizodni uzmaydi (chegarasi qoidada).',
  },
]

export const SORTS: readonly { id: MatrixSort; label: string }[] = [
  { id: 'consecutive_desc', label: 'Ketma-ket o‘sishlar' },
  { id: 'cumulative_desc', label: 'Epizod jami o‘sishi (R)' },
  { id: 'last_change_desc', label: 'Oxirgi kun o‘zgarishi' },
  { id: 'entity', label: 'Korxona nomi' },
]

/** Registries the matrix can filter by. Their names and legal sources come from GET /regulatory/registries. */
export const REGISTRY_IDS: readonly RegistryId[] = ['exchange_listed', 'essential_goods']

/** Plain descriptions shown only until the registry API answers (no legal citation is stated from the client). */
export const REGISTRY_FALLBACK: Record<RegistryId, string> = {
  exchange_listed: 'Birjada sotiladigan tovarlar',
  essential_goods: 'Ijtimoiy ahamiyatga ega tovarlar',
}

export const DEFAULT_FILTERS: MatrixFilters = {
  dataset: null,
  registry: null,
  products: [],
  entities: [],
  priceType: null,
  from: null,
  to: null,
  mode: 'strict',
  minMove: 0,
  sort: 'consecutive_desc',
  page: 0,
  synthetic: false,
  view: 'both',
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

function isoDate(value: string | null): string | null {
  if (!value || !ISO_DATE.test(value)) return null
  const d = new Date(`${value}T00:00:00Z`)
  return Number.isNaN(d.getTime()) || d.toISOString().slice(0, 10) !== value ? null : value
}

function oneOf<T extends string>(value: string | null, allowed: readonly T[], fallback: T): T {
  return value !== null && (allowed as readonly string[]).includes(value) ? (value as T) : fallback
}

function unique(values: string[], max: number): string[] {
  return [...new Set(values.map((v) => v.trim()).filter(Boolean))].slice(0, max)
}

export function parseFilters(params: URLSearchParams): MatrixFilters {
  const minMove = Number(params.get('min_move'))
  const page = Number(params.get('page'))
  return {
    dataset: params.get('dataset') || null,
    registry: oneOf<RegistryId | ''>(params.get('registry'), ['exchange_listed', 'essential_goods'], '') || null,
    products: unique(params.getAll('product'), MAX_PRODUCTS),
    entities: unique(params.getAll('entity'), MAX_ENTITIES),
    priceType: params.get('price_type') || null,
    from: isoDate(params.get('from')),
    to: isoDate(params.get('to')),
    mode: oneOf(params.get('mode'), EPISODE_MODES.map((m) => m.id), DEFAULT_FILTERS.mode),
    minMove: Number.isFinite(minMove) && minMove >= 0 && minMove <= 50 ? minMove : 0,
    sort: oneOf(params.get('sort'), SORTS.map((s) => s.id), DEFAULT_FILTERS.sort),
    page: Number.isInteger(page) && page > 0 ? page : 0,
    synthetic: params.get('eval') === '1',
    view: oneOf<CellView>(params.get('view'), ['both', 'price', 'change'], 'both'),
  }
}

/** URL parameters for the filters; defaults are left out. */
export function toSearchParams(filters: MatrixFilters): URLSearchParams {
  const p = new URLSearchParams()
  if (filters.synthetic) p.set('eval', '1')
  if (filters.dataset) p.set('dataset', filters.dataset)
  if (filters.registry) p.set('registry', filters.registry)
  filters.products.forEach((v) => p.append('product', v))
  filters.entities.forEach((v) => p.append('entity', v))
  if (filters.priceType) p.set('price_type', filters.priceType)
  if (filters.from) p.set('from', filters.from)
  if (filters.to) p.set('to', filters.to)
  if (filters.mode !== DEFAULT_FILTERS.mode) p.set('mode', filters.mode)
  if (filters.minMove > 0) p.set('min_move', String(filters.minMove))
  if (filters.sort !== DEFAULT_FILTERS.sort) p.set('sort', filters.sort)
  if (filters.page > 0) p.set('page', String(filters.page))
  if (filters.view !== DEFAULT_FILTERS.view) p.set('view', filters.view)
  return p
}

/**
 * The matrix request (query parameters of GET /surveillance/uzex/matrix and matrix.xlsx). Null when no dataset is
 * chosen yet: the server requires one.
 */
export function toMatrixQuery(filters: MatrixFilters): MatrixRequest | null {
  if (!filters.dataset) return null
  return {
    dataset_id: filters.dataset,
    registry_id: filters.registry,
    product_key: filters.products,
    entity_id: filters.entities,
    price_type: filters.priceType,
    date_from: filters.from,
    date_to: filters.to,
    mode: filters.mode,
    min_move_pct: filters.minMove,
    sort: filters.sort,
    limit: PAGE_SIZE,
    offset: filters.page * PAGE_SIZE,
  }
}

/** Query string for a GET endpoint: lists repeat the key, empty values are left out (API conventions). */
export function toQueryString(query: object): string {
  const p = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) value.forEach((v) => p.append(key, String(v)))
    else p.set(key, String(value))
  }
  return p.toString()
}

/** Filter changes go back to the first page; paging alone keeps the rest. */
export function withFilters(current: MatrixFilters, change: Partial<MatrixFilters>): MatrixFilters {
  const pageOnly = Object.keys(change).every((k) => k === 'page' || k === 'view')
  return { ...current, ...change, page: pageOnly ? (change.page ?? current.page) : 0 }
}

/** Number of filters the analyst set beyond the dataset (for the "Filtrlar (3)" button on small screens). */
export function activeFilterCount(f: MatrixFilters): number {
  return (
    (f.registry ? 1 : 0) +
    f.products.length +
    f.entities.length +
    (f.priceType ? 1 : 0) +
    (f.from ? 1 : 0) +
    (f.to ? 1 : 0) +
    (f.mode !== DEFAULT_FILTERS.mode ? 1 : 0) +
    (f.minMove > 0 ? 1 : 0)
  )
}

/** Datasets listed in the current mode: observed-family normally, synthetic evaluation only in its explicit mode. */
export function eligibleDatasets(all: readonly SurveillanceDataset[], synthetic: boolean): SurveillanceDataset[] {
  return all.filter((d) => (synthetic ? d.data_class === 'synthetic_evaluation' : !NON_OBSERVED.has(d.data_class)))
}

/**
 * The surveillance datasets a screen may use (README decision 53): the observed ones; without any, or on purpose
 * with eval=1, the organizer's synthetic sample as labelled demo data. Never both.
 */
export function surveillancePool(all: readonly SurveillanceDataset[], synthetic: boolean): { pool: SurveillanceDataset[]; demo: boolean } {
  const observed = eligibleDatasets(all, false)
  const demo = synthetic || observed.length === 0
  return { pool: demo ? eligibleDatasets(all, true) : observed, demo }
}

/** Search parameters of the enterprise series page for a matrix row. */
export function seriesSearch(row: MatrixRow, dataset: string, synthetic: boolean, date: string | null): string {
  const p = new URLSearchParams({ dataset, product: row.product_key, price_type: row.price_type })
  if (date) p.set('date', date)
  else if (row.current_episode) p.set('episode', row.current_episode.episode_key)
  if (synthetic) p.set('eval', '1')
  return p.toString()
}
