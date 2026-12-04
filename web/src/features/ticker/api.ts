import { useQuery, type QueryClient } from '@tanstack/react-query'
import { getJson } from '../../api/client'
import { formatDate, formatDecimalString, formatMonth, formatPercent } from '../../lib/format'
import type { TerminalState } from '../../workspace/terminal'
import type {
  MarketWatchChange,
  MarketWatchGroup,
  MarketWatchOut,
  MarketWatchPoint,
  MarketWatchQuery,
  MarketWatchRow,
  MarketWatchValue,
} from './types'

export const MARKET_WATCH_PATH = '/api/v1/observations/market-watch'

/** The registry the ticker follows: the essential goods (directive 11 §8), resolved by the read model. */
export const TICKER_REGISTRY = 'essential_goods' as const

/** The read-model request for the terminal state: its market, place, dataset and origin (decision 62). */
export function tickerQuery(state: TerminalState): MarketWatchQuery {
  const query: MarketWatchQuery = { registry: TICKER_REGISTRY }
  if (state.market) query.market = state.market
  if (state.region) query.region = state.region
  if (state.district) query.district = state.district
  if (state.dataset_id) query.dataset_id = state.dataset_id
  // The read model knows observed and synthetic rows; a simulation's own prices are not market rows.
  if (state.origin === 'observed' || state.origin === 'synthetic') query.origin = state.origin
  return query
}

/**
 * The market read model for one view (decision 66: one call, the server computes every change). Refreshed every five
 * minutes while the page is visible, so a newly published observation reaches the ticker; nothing is simulated between.
 */
/** One market read model request: its key and fetch, shared by the hook and the sign-in's prefetch. */
export function marketWatchOptions(query: MarketWatchQuery) {
  return {
    queryKey: ['observations', 'market-watch', query] as const,
    queryFn: () => getJson<MarketWatchOut>(MARKET_WATCH_PATH, { ...query }),
    staleTime: 60_000,
  }
}

export function useMarketWatch(query: MarketWatchQuery) {
  return useQuery({ ...marketWatchOptions(query), refetchInterval: 5 * 60_000 })
}

/**
 * Warms the market read model the workspace opens on (the ticker's request, which /monitoring's movers and market
 * watch share), so a judge's first screen does not wait for it after sign-in (review R3). A failure is left to the
 * screen's own request, which retries and states it.
 */
export function prefetchMarketWatch(client: QueryClient): Promise<void> {
  return client.prefetchQuery(marketWatchOptions({ registry: TICKER_REGISTRY }))
}

export interface TickerGroup {
  group: MarketWatchGroup
  rows: MarketWatchRow[]
}

/**
 * The rows the ticker shows, group by group (observed, synthetic, demo are never mixed). With a dataset selected, its
 * rows; otherwise the curated default (`primary`), or every row of a group that has no default (demo rows stand in
 * only for products without observed rows, so they are all shown).
 */
export function tickerGroups(out: MarketWatchOut, datasetId?: string | null): TickerGroup[] {
  return out.groups
    .map((group) => {
      const rows = datasetId
        ? group.rows.filter((r) => r.dataset_id === datasetId)
        : group.rows.some((r) => r.primary)
          ? group.rows.filter((r) => r.primary)
          : group.rows
      // Rows whose source stopped reporting (coverage.stale) stay, dimmed and labelled, after the current ones.
      return { group, rows: [...rows.filter((r) => !isStale(r)), ...rows.filter(isStale)] }
    })
    .filter((g) => g.rows.length > 0)
}

/** Prices of 1 000 and more without decimals, smaller ones with two (display rounding of the server's exact value). */
function decimalsFor(...values: string[]): number {
  return values.some((v) => Math.abs(Number(v)) >= 1000) ? 0 : 2
}

/** The latest price as the source gives it: one value, or the reported min-max as a band (never one price). */
export function priceText(v: Pick<MarketWatchValue, 'value' | 'value_min' | 'value_max'>): string {
  if (v.value != null) return formatDecimalString(v.value, decimalsFor(v.value))
  if (v.value_min != null && v.value_max != null) {
    const d = decimalsFor(v.value_min, v.value_max)
    return `${formatDecimalString(v.value_min, d)}–${formatDecimalString(v.value_max, d)}`
  }
  return '–'
}

/** The row's source stopped reporting: its latest price is old (the read model's coverage.stale). */
export function isStale(row: MarketWatchRow): boolean {
  return row.coverage?.stale === true
}

/** The latest comparable change: the step to the previous observation, as the server states it. */
export function latestChange(row: MarketWatchRow): MarketWatchChange | null {
  return row.changes.find((c) => c.interval === 'previous') ?? row.changes[0] ?? null
}

export type Direction = 'up' | 'down' | 'flat'

/** The direction of a comparable change, read from the sign the server computed. */
export function directionOf(change: MarketWatchChange): Direction | null {
  if (!change.comparable || change.pct_change == null) return null
  // A change that rounds to 0,00 % (the two decimals shown) is flat, never a red or green pill (review's nit).
  return change.pct_change >= 0.005 ? 'up' : change.pct_change <= -0.005 ? 'down' : 'flat'
}

export function changeText(change: MarketWatchChange): string {
  const pct = change.pct_change ?? null
  // A change that rounds to 0,00 % prints as 0,00 %, never −0,00 % (it is also flat in directionOf).
  return formatPercent(pct !== null && Math.abs(pct) < 0.005 ? 0 : pct, 2)
}

/** A period at the change's own grain: dd.mm for days and weeks, "okt 2026" for months. */
function periodShort(period: string, basis: MarketWatchChange['basis']): string {
  return basis === 'month' ? formatMonth(period) : formatDate(period).slice(0, 5)
}

/** The two observations compared, e.g. "16.11–23.11" (the interval is always stated). */
export function intervalText(change: MarketWatchChange): string {
  if (!change.from_period) return periodShort(change.to_period, change.basis)
  return `${periodShort(change.from_period, change.basis)}–${periodShort(change.to_period, change.basis)}`
}

export const MARKET_LABEL: Record<MarketWatchRow['market_type'], string> = {
  exchange: 'Birja',
  wholesale: 'Ulgurji',
  retail: 'Chakana',
}

export const FREQ_LABEL: Record<MarketWatchRow['freq'], string> = { day: 'kunlik', week: 'haftalik', month: 'oylik' }

export const FRESHNESS_LABEL: Record<MarketWatchRow['source']['freshness'], string> = {
  fresh: 'yangi',
  stale: 'eskirgan',
  static: 'statik',
  never: 'olinmagan',
}

/** The observation date at the row's grain. */
export function dateText(row: MarketWatchRow): string {
  return row.freq === 'month' ? formatMonth(row.latest.period) : formatDate(row.latest.period)
}

/** The unit shown after the price: the server's label, or only the currency when the source states no unit. */
export function unitText(row: MarketWatchRow): string {
  return row.price_unit_label ?? 'so‘m'
}

/** The spec when it says more than the product's name (two flours, many urea lots). */
export function specOf(row: MarketWatchRow): string | null {
  return row.spec_label && row.spec_label !== row.product_label ? row.spec_label : null
}

/** One sentence that states everything the item shows, for its title and assistive technology. */
export function describeRow(row: MarketWatchRow): string {
  const spec = specOf(row)
  const unit = row.price_unit_label ?? 'so‘m, birlik manbada ko‘rsatilmagan'
  const change = latestChange(row)
  const changePart = !change
    ? 'O‘zgarish yo‘q.'
    : change.comparable && change.pct_change != null
      ? `O‘zgarish ${intervalText(change)}: ${changeText(change)}.`
      : `O‘zgarish taqqoslanmaydi${change.reason ? `: ${change.reason}` : '.'}`
  return [
    `${row.product_label}${spec ? ` (${spec})` : ''}: ${priceText(row.latest)} ${unit}, ${row.price_type_label.toLowerCase()}, ${dateText(row)}, ${FREQ_LABEL[row.freq]}.`,
    changePart,
    `${MARKET_LABEL[row.market_type]}. Manba: ${row.source.label}, ${FRESHNESS_LABEL[row.source.freshness]}.`,
    ...(isStale(row) ? [`Eskirgan: manba yangi kuzatuv bermayapti${row.coverage.note ? ` (${row.coverage.note})` : ''}.`] : []),
  ].join(' ')
}

const time = (period: string) => Date.parse(`${period.slice(0, 10)}T00:00:00Z`)

/**
 * The sparkline's shapes over the observed points, placed by date so gaps stay visible: a line through single values,
 * or the min-max band. None with fewer than three points (not enough history to draw).
 */
export function sparkShapes(points: MarketWatchPoint[], width: number, height: number): { line?: string; band?: string } | null {
  const values = points.filter((p) => p.value != null)
  const bands = points.filter((p) => p.value_min != null && p.value_max != null)
  const series = values.length >= bands.length ? values : bands
  if (series.length < 3) return null
  const xs = series.map((p) => time(p.period))
  const ys = values.length >= bands.length ? values.map((p) => Number(p.value)) : bands.flatMap((p) => [Number(p.value_min), Number(p.value_max)])
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)]
  const [y0, y1] = [Math.min(...ys), Math.max(...ys)]
  const pad = 1
  const x = (t: number) => (x1 === x0 ? width / 2 : pad + ((t - x0) / (x1 - x0)) * (width - 2 * pad))
  const y = (v: number) => (y1 === y0 ? height / 2 : height - pad - ((v - y0) / (y1 - y0)) * (height - 2 * pad))
  const pt = (t: number, v: number) => `${x(t).toFixed(1)} ${y(v).toFixed(1)}`
  if (values.length >= bands.length) {
    return { line: `M${values.map((p, i) => pt(xs[i], Number(p.value))).join(' L')}` }
  }
  const top = bands.map((p, i) => pt(xs[i], Number(p.value_max)))
  const bottom = bands.map((p, i) => pt(xs[i], Number(p.value_min))).reverse()
  return { band: `M${top.join(' L')} L${bottom.join(' L')} Z` }
}
