/**
 * Display helpers of the market-watch panel and the heatmap (directive 11 §8, 11.WATCH). Every figure comes from data's
 * read model (GET /observations/market-watch) and the intl benchmark provider; these functions only filter and format.
 */
import { formatPercent } from '../../lib/format'
import { EMPTY_TERMINAL_STATE, terminalHref, type TerminalState } from '../../workspace/terminal'
import type { MarketWatchGroup, MarketWatchQuery, MarketWatchRow } from '../ticker/types'

export type RegistryChoice = 'all' | 'essential_goods' | 'exchange_listed'
export type MarketChoice = 'all' | 'exchange' | 'retail'

export interface WatchFilters {
  search: string
  registry: RegistryChoice
  market: MarketChoice
  /** SOATO code of a region, or '' for the national rows only. */
  region: string
}

export const DEFAULT_FILTERS: WatchFilters = { search: '', registry: 'essential_goods', market: 'all', region: '' }

export const REGISTRY_OPTIONS: readonly { id: RegistryChoice; label: string }[] = [
  { id: 'essential_goods', label: 'Muhim tovarlar' },
  { id: 'exchange_listed', label: 'Birja tovarlari' },
  { id: 'all', label: 'Barchasi' },
]

export const MARKET_OPTIONS: readonly { id: MarketChoice; label: string }[] = [
  { id: 'all', label: 'Barcha bozorlar' },
  { id: 'exchange', label: 'Birja va ulgurji' },
  { id: 'retail', label: 'Chakana' },
]

export const MARKET_TYPE_LABEL: Record<MarketWatchRow['market_type'], string> = {
  exchange: 'Birja',
  wholesale: 'Ulgurji',
  retail: 'Chakana',
}

const INTERVAL_LABEL: Record<string, string> = { previous: 'oldingi davrga', '1W': '1 haftada', '1M': '1 oyda' }

/**
 * The read-model request of the filters: the server filters registry, market and region; the search stays local.
 * For the same filters it is the ticker's own request (ticker/api.ts), so the views on one page share one fetch.
 */
export function watchQuery(f: WatchFilters): MarketWatchQuery {
  const query: MarketWatchQuery = {}
  if (f.registry !== 'all') query.registry = f.registry
  if (f.market !== 'all') query.market = f.market
  if (f.region) query.region = f.region
  return query
}

/**
 * The groups the watch and the heatmap show: never the synthetic demo group (decision 53 rows; PRODUCT.md data rule 3).
 * They are dropped here rather than with the read model's include_demo, which would split the fetch shared with the
 * ticker. Observed prices show, and the organizer sample under the terminal's synthetic origin.
 */
export function shownGroups(groups: readonly MarketWatchGroup[]): MarketWatchGroup[] {
  return groups.filter((g) => !g.demo)
}

/**
 * The heatmap's request in a terminal slot: the terminal's market and region, like the watch beside it, and always
 * observed prices (PRODUCT.md: the heatmap shows real observed changes). With no origin, or the observed one, it is
 * the watch's own request, so both share one fetch.
 */
export function terminalHeatmapQuery(state: Pick<TerminalState, 'market' | 'region' | 'origin'>): MarketWatchQuery {
  const query = watchQuery({ ...DEFAULT_FILTERS, market: state.market ?? 'all', region: state.region ?? '' })
  return state.origin === 'observed' || state.origin === 'synthetic' ? { ...query, origin: 'observed' } : query
}

/** Shown on the terminal heatmap while the terminal's origin is the organizer sample, which the watch then shows. */
export const OBSERVED_ONLY_NOTE =
  'Issiqlik xaritasi faqat kuzatilgan narxlarni ko‘rsatadi: tashkilotchi namunasi (sintetik baholash) bu xaritada ko‘rsatilmaydi.'

/** Rows whose product, specification or source text contains the search (case and apostrophe forms ignored). */
export function matchesSearch(row: MarketWatchRow, search: string): boolean {
  const needle = fold(search)
  if (!needle) return true
  return [row.product_label, row.spec_label, row.source_label, row.category]
    .filter((s): s is string => Boolean(s))
    .some((s) => fold(s).includes(needle))
}

function fold(s: string): string {
  return s
    .trim()
    .toLocaleLowerCase('uz')
    .replace(/[ʻʼ‘’`']/g, "'")
}

/** The first comparable change the server computed, with its interval in words; null when none is comparable. */
export function firstChange(row: MarketWatchRow): { pct: number; label: string } | null {
  const change = row.changes.find((c) => c.comparable && c.pct_change !== null && c.pct_change !== undefined)
  if (!change || change.pct_change === null || change.pct_change === undefined) return null
  return { pct: change.pct_change, label: INTERVAL_LABEL[change.interval] ?? change.interval }
}

/** Whether any row of the response carries the intl benchmark (the column is shown only then). */
export function hasBenchmark(rows: readonly MarketWatchRow[]): boolean {
  return rows.some((r) => r.benchmark !== null && r.benchmark !== undefined)
}

/** The precision a change is shown at (lib/format's formatPercent default). */
export const PCT_DECIMALS = 1

/** A change whose magnitude rounds to zero at the shown precision ("0,0%") is flat: no colour and no sign. */
export function isFlat(pct: number): boolean {
  return Number(Math.abs(pct).toFixed(PCT_DECIMALS)) === 0
}

/** The direction of a computed change, for the up and down market colours (the sign is printed too: never colour alone). */
export function direction(pct: number): 'up' | 'down' | 'flat' {
  return isFlat(pct) ? 'flat' : pct > 0 ? 'up' : 'down'
}

/** A change as shown: signed, or "0,0%" with no sign when it rounds to zero (never "−0,0%"). */
export function formatChange(pct: number): string {
  return formatPercent(isFlat(pct) ? 0 : pct, PCT_DECIMALS)
}

/** One tile per product in a group: its curated primary row when it has one, else its first row. */
export function oneRowPerProduct(rows: readonly MarketWatchRow[]): MarketWatchRow[] {
  const byProduct = new Map<string, MarketWatchRow>()
  for (const row of rows) {
    const kept = byProduct.get(row.product_id)
    if (!kept || (!kept.primary && row.primary)) byProduct.set(row.product_id, row)
  }
  return [...byProduct.values()]
}

export const HEAT_STEPS = 4

/**
 * The colour step of a change, 1 to HEAT_STEPS, relative to the largest absolute change on screen (the scale comes
 * from the data shown, not from a fixed threshold); 0 for no change.
 */
export function heatStep(pct: number, maxAbs: number): number {
  if (isFlat(pct) || maxAbs <= 0) return 0
  return Math.min(HEAT_STEPS, Math.max(1, Math.ceil((HEAT_STEPS * Math.abs(pct)) / maxAbs)))
}

/** The /grafik link of a tile: the terminal's keys for its product, dataset and price type. */
export function tileHref(row: MarketWatchRow): string {
  return terminalHref('/grafik', EMPTY_TERMINAL_STATE, {
    product_id: row.product_id,
    product_key: row.product_key,
    dataset_id: row.dataset_id,
    price_type: row.price_type,
    market: row.market_type === 'retail' ? 'retail' : 'exchange',
  })
}
