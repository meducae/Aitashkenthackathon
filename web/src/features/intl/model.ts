/**
 * Display helpers of the market-watch panel (directive 11 §8, 11.WATCH). Every figure comes from data's read model
 * (GET /observations/market-watch) and the intl benchmark provider; these functions only filter and format.
 */
import type { MarketWatchQuery, MarketWatchRow } from '../ticker/types'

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

/** The read-model request of the filters: the server filters registry, market and region; the search stays local. */
export function watchQuery(f: WatchFilters): MarketWatchQuery {
  const query: MarketWatchQuery = {}
  if (f.registry !== 'all') query.registry = f.registry
  if (f.market !== 'all') query.market = f.market
  if (f.region) query.region = f.region
  return query
}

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

/** The direction of a computed change, for the up and down market colours (the sign is printed too: never colour alone). */
export function direction(pct: number): 'up' | 'down' | 'flat' {
  return pct > 0 ? 'up' : pct < 0 ? 'down' : 'flat'
}
