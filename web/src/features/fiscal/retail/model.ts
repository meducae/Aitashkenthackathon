/**
 * Pure mappings for /chakana: labels of the server's codes, and readers from analytics results to chart points and
 * choices. Values are read by column name from the server's tables; nothing is computed here but grouping and order.
 */
import type { AnalyticResult } from './api'

export type ResultTableData = NonNullable<AnalyticResult['tables']>[number]
type Row = unknown[]
export type Tone = 'success' | 'warning' | 'critical' | 'neutral' | 'info'

export function tableOf(result: AnalyticResult | undefined, name: string): ResultTableData | null {
  return result?.tables?.find((t) => t.name === name) ?? null
}

export function cell(table: ResultTableData, row: Row, name: string): unknown {
  const i = table.columns.findIndex((c) => c.name === name)
  return i < 0 ? undefined : row[i]
}

export function factOf(result: AnalyticResult | undefined, name: string): unknown {
  return result?.facts?.find((f) => f.name === name)?.value
}

/** Availability states (directive 09 §6.4). The last two are gaps in the data, never a statement about the product. */
export const STATE: Record<string, { label: string; tone: Tone; gap?: boolean }> = {
  AVAILABLE: { label: 'Mavjud', tone: 'success' },
  LIMITED_AVAILABILITY: { label: 'Cheklangan', tone: 'warning' },
  UNAVAILABLE: { label: 'Mavjud emas', tone: 'critical' },
  NOT_LISTED: { label: 'Ro‘yxatda yo‘q', tone: 'critical' },
  UNKNOWN: { label: 'Noma’lum', tone: 'neutral', gap: true },
  COLLECTION_FAILED: { label: 'Yig‘ish muvaffaqiyatsiz', tone: 'neutral', gap: true },
}

export const RELATION: Record<string, string> = {
  EXACT_PRODUCT_MATCH: 'Aniq mahsulot (GTIN)',
  COMPARABLE_UNIT_PRICE: 'Birlik narxi solishtiriladi',
  CATEGORY_ALTERNATIVE: 'Toifadagi muqobil',
  POTENTIAL_SUBSTITUTE: 'Ehtimoliy o‘rinbosar',
  UNRESOLVED_MATCH: 'Aniqlanmagan',
}

export const METHOD: Record<string, string> = {
  gtin: 'GTIN',
  attribute_rules: 'Nom, qadoq va birlik qoidasi',
  fuzzy_name: 'Nom o‘xshashligi',
  analyst: 'Tahlilchi',
  demo_seed: 'Namuna',
}

export const EVENT: Record<string, string> = {
  disappeared: 'Yo‘qoldi',
  returned: 'Qaytdi',
  changed: 'Holat o‘zgardi',
  decline_before_increase: 'Narx oshishidan oldin kamayish',
}

export const AFTER: Record<string, string> = {
  returned_to_regular: 'Odatiy narxga qaytdi',
  structural_increase: 'Tarkibiy oshish',
  lower_regular: 'Odatiy narx pasaydi',
  ongoing: 'Davom etmoqda',
  insufficient_after: 'Keyingi kuzatuv yetarli emas',
}

export const SIGNAL: Record<string, string> = {
  inflated_reference: 'Ko‘rsatilgan odatiy narx kuzatilganidan yuqori',
  discount_not_below_reference: 'Aksiya narxi 30 kunlik o‘rtachadan past emas',
  repeated_discount: 'Doimiy aksiya',
}

export const RUN_STATUS: Record<string, { label: string; tone: Tone }> = {
  complete: { label: 'To‘liq', tone: 'success' },
  partial: { label: 'Qisman', tone: 'warning' },
  failed: { label: 'Muvaffaqiyatsiz', tone: 'critical' },
}

/** A display value for a server code in a named column; other values pass through. */
export function label(column: string, value: unknown): string | null {
  if (value === null || value === undefined) return null
  const v = String(value)
  if (column === 'availability_status' || column === 'from_state' || column === 'to_state') return STATE[v]?.label ?? v
  if (column === 'relation' || column === 'effective_relation') return RELATION[v] ?? v
  if (column === 'method') return METHOD[v] ?? v
  if (column === 'event') return EVENT[v] ?? v
  if (column === 'after') return AFTER[v] ?? v
  if (column === 'signals') return v.split(', ').map((s) => SIGNAL[s] ?? s).join('; ')
  return null
}

export interface ProductChoice {
  key: string
  label: string
}

/**
 * Price series a user can open: one per product key (an exact GTIN across retailers, or a confirmed SKU), the ones
 * that span the most retailers first.
 */
export function productChoices(products: ResultTableData): ProductChoice[] {
  const seen = new Map<string, { name: string; gtin: string; retailers: Set<string> }>()
  for (const row of products.rows as Row[]) {
    const key = cell(products, row, 'product_key')
    if (typeof key !== 'string') continue
    const retailer = String(cell(products, row, 'retailer_id'))
    const found = seen.get(key)
    if (found) {
      found.retailers.add(retailer)
      continue
    }
    const identity = String(cell(products, row, 'identity_id') ?? '')
    const gtin = identity.startsWith('gtin:') ? ` · GTIN ${identity.slice(5).replace(/^0+/, '')}` : ''
    seen.set(key, { name: String(cell(products, row, 'product_name')), gtin, retailers: new Set([retailer]) })
  }
  return [...seen.entries()]
    .map(([key, p]) => ({ key, count: p.retailers.size, label: `${p.name} — ${[...p.retailers].join(', ')}${p.gtin}` }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label))
    .map(({ key, label }) => ({ key, label }))
}

export interface HistoryPoint {
  date: string
  entity: string
  unitPrice: number | null
  shelf: string | null
  status: string
  basis: string
  promotion: boolean
  inSeries: boolean
}

export function historyPoints(history: ResultTableData): HistoryPoint[] {
  return (history.rows as Row[]).map((row) => ({
    date: String(cell(history, row, 'obs_date')),
    entity: String(cell(history, row, 'entity_id')),
    unitPrice: typeof cell(history, row, 'unit_price') === 'number' ? Number(cell(history, row, 'unit_price')) : null,
    shelf: (cell(history, row, 'shelf_price') as string | null) ?? null,
    status: String(cell(history, row, 'availability_status')),
    basis: String(cell(history, row, 'availability_basis')),
    promotion: cell(history, row, 'promotion_status') === 'promotion',
    inSeries: cell(history, row, 'in_series') === true,
  }))
}

/** Entities in first-seen order (stable across renders). */
export function entitiesOf(points: readonly HistoryPoint[]): string[] {
  return [...new Set(points.map((p) => p.entity))]
}

/** Days on which the retailer's collection failed or the listing was partial: drawn as gaps, never as stockouts. */
export function gapDays(points: readonly HistoryPoint[]): string[] {
  return [...new Set(points.filter((p) => STATE[p.status]?.gap).map((p) => p.date))].sort()
}
