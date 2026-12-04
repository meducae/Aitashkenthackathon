/**
 * Presentation model of the Monitoring Center (/monitoring). Every figure comes from the surveillance, observations,
 * sources and regulatory APIs; this module only picks datasets, builds links and reads the last row of a series.
 */
import type { AnalyticResult, ObservationDatasetOut } from '../../api/generated/contracts'
import type { components } from '../../api/generated/openapi'
import { formatDate, formatMonth, formatPercent } from '../../lib/format'
import type { BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import type { TerminalState } from '../../workspace/terminal/state'
import { signalKindLabel } from '../uzex/present'
import type { Episode, SurveillanceDataset, SurveillanceSignal } from '../uzex/types'

export interface MonitoringParams {
  /** Surveillance dataset of the events and episodes panels; null: the first eligible one. */
  dataset: string | null
  /** The organizer's synthetic sample on purpose (eval=1), even where observed data exists. */
  synthetic: boolean
  /** Product key of the market panels (map and series); null: the default product. */
  product: string | null
}

/**
 * How many counted cases come from the organizer's sample (each case says so: `demo`), and whether all of them do. "All"
 * needs every counted case on the page; a page that lists fewer than its total never claims it.
 */
export function sampleCases(page: { total: number; items?: readonly { demo: boolean }[] } | undefined): { count: number; all: boolean } {
  const items = page?.items ?? []
  const count = items.filter((c) => c.demo).length
  return { count, all: page !== undefined && page.total > 0 && items.length === page.total && count === page.total }
}

/**
 * /monitoring's selection, read from the terminal state (decision 62): the surveillance dataset (`dataset_id`, legacy
 * `dataset`), the organizer's sample on purpose (`origin=synthetic`, legacy `eval=1`) and the market panels' product
 * (`product_key`, legacy `product`). The page and its map read one state, so a deep link survives the terminal state's
 * migration of legacy keys (the map's mount used to rewrite `?dataset=…&eval=1` into keys this page never read).
 */
export function monitoringSelection(state: Pick<TerminalState, 'dataset_id' | 'origin' | 'product_key'>): MonitoringParams {
  return { dataset: state.dataset_id, synthetic: state.origin === 'synthetic', product: state.product_key }
}

/** "2026-11-23" → "23 noy", a card's date (directive 12 §1: «Haftalik · 25 noy · Manba»). */
export function shortDay(iso: string): string {
  return `${Number(iso.slice(8, 10))} ${formatMonth(iso).split(' ')[0]}`
}

/** The scope the KPIs, ranking and queue count (GET /surveillance/*?scope=, directive 12 §5.1). */
export type SurveillanceScope = 'all' | 'social_basket'

/** The scopes' names as GET /surveillance/summary states them (scope_label). */
export const SCOPE_LABEL: Record<SurveillanceScope, string> = {
  all: 'Barcha birja shartnomalari',
  social_basket: 'Ijtimoiy savat',
}

type SurveillanceEvent = components['schemas']['SurveillanceEvent']
type EventMember = components['schemas']['EventMember']

/** A queue event as GET /surveillance/events serves it: only the fields the Monitoring queue reads. */
export type QueueEvent = Pick<
  SurveillanceEvent,
  | 'event_key'
  | 'dataset_id'
  | 'entity_id'
  | 'entity_label'
  | 'product_key'
  | 'product_label'
  | 'unit_label'
  | 'contract_ids'
  | 'start_date'
  | 'end_date'
  | 'status'
  | 'priority_tier'
> & { members: Pick<EventMember, 'price_type' | 'price_type_label' | 'episode_key' | 'cumulative_pct' | 'status'>[] }

/** The member an event opens on: its largest cumulative increase (R), the one the queue states first. */
export function leadMember(event: QueueEvent): QueueEvent['members'][number] | undefined {
  return [...event.members].sort((a, b) => b.cumulative_pct - a.cumulative_pct)[0]
}

/** A ranked contract's series on the UZEX page (its seller, product and price type). */
export function moverHref(row: { entity_id: string; product_key: string; price_type: string }, datasetId: string, synthetic: boolean): string {
  return seriesPath(row.entity_id, { dataset: datasetId, product: row.product_key, price_type: row.price_type }, synthetic)
}

/** The evidence of an event: its lead member's series with the episode chosen (the UZEX signal and evidence page). */
export function eventHref(event: QueueEvent, synthetic: boolean): string | null {
  const lead = leadMember(event)
  if (!lead) return null
  return seriesPath(
    event.entity_id,
    { dataset: event.dataset_id, product: event.product_key, price_type: lead.price_type, episode: lead.episode_key },
    synthetic,
  )
}

/** A dataset's product names from the observation catalogue (the Uzbek labels the queue shows), by product key. */
export function productLabelOf(catalogue: readonly ObservationDatasetOut[] | undefined, datasetId: string) {
  // A response that is not the catalogue (a stub, an error body) names nothing.
  const list: readonly ObservationDatasetOut[] = Array.isArray(catalogue) ? catalogue : []
  const keys = list.find((d) => d.dataset_id === datasetId)?.product_keys ?? []
  const labels = new Map(keys.map((k) => [k.product_key, k.label]))
  return (productKey: string | null | undefined): string | undefined => (productKey ? labels.get(productKey) : undefined)
}

const DAY_MS = 86_400_000
const PRICE_TYPE_SHORT: Record<string, string> = { range_max: 'maksimal narx', range_min: 'minimal narx' }

/**
 * A signal as one line built from its own fields, never its stored title (which names the product in the source's
 * Russian and rounds its own measure): the kind, the price type, the measure with its span, the seller and the Uzbek
 * product label. «bir kunda» only when the compared dates are one day apart; otherwise the dates themselves.
 */
export function signalLine(signal: SurveillanceSignal, productLabel: string | undefined): string {
  const o = signal.observed
  const span = (from: string, to: string) => (from === to ? formatDate(to) : `${formatDate(from)}–${formatDate(to)}`)
  let measure: string
  if (typeof o.change_pct === 'number') {
    const from = typeof o.previous_date === 'string' ? o.previous_date : null
    const oneDay = from !== null && Date.parse(signal.end_date) - Date.parse(from) === DAY_MS
    measure = `${formatPercent(o.change_pct, 2)} ${oneDay ? 'bir kunda' : span(from ?? signal.start_date, signal.end_date)}`
  } else if (typeof o.cumulative_pct === 'number') {
    const times = typeof o.increases === 'number' ? `${o.increases} marta, ` : ''
    const from = typeof o.before_date === 'string' ? o.before_date : signal.start_date
    measure = `${times}jami ${formatPercent(o.cumulative_pct, 2)}, ${span(from, signal.end_date)}`
  } else {
    measure = span(signal.start_date, signal.end_date)
  }
  const type = signal.price_type ? PRICE_TYPE_SHORT[signal.price_type] : undefined
  const head = `${signalKindLabel(signal.kind)}${type ? `, ${type}` : ''} ${measure}`
  const who = [signal.entity_label, productLabel].filter(Boolean).join(' · ')
  return who ? `${head} — ${who}` : head
}

/** Shared with /uzex: observed surveillance data, or the organizer's sample as labelled demo data (decision 53). */
export { surveillancePool } from '../uzex/filters'

/** A dataset's schedule state from GET /sources/data-freshness: overdue, on time, or no schedule to judge by. */
export type FreshnessStatus = 'overdue' | 'on_time' | 'unscheduled'

export function freshnessStatus(overdue: boolean | null | undefined): FreshnessStatus {
  return overdue === true ? 'overdue' : overdue === false ? 'on_time' : 'unscheduled'
}

export const FRESHNESS_STATUS: Record<FreshnessStatus, { label: string; tone: BadgeTone; icon: IconName }> = {
  overdue: { label: 'Kechikmoqda', tone: 'warning', icon: 'hourglass' },
  on_time: { label: 'O‘z vaqtida', tone: 'success', icon: 'check-circle' },
  unscheduled: { label: 'Jadval belgilanmagan', tone: 'neutral', icon: 'calendar' },
}

function seriesPath(entityId: string, query: Record<string, string>, synthetic: boolean): string {
  const qs = new URLSearchParams(query)
  if (synthetic) qs.set('eval', '1')
  return `/uzex/${encodeURIComponent(entityId)}?${qs}`
}

/** The episode's analysis page on /uzex. */
export function episodeHref(ep: Episode, synthetic: boolean): string {
  return seriesPath(
    ep.entity_id,
    { dataset: ep.dataset_id, product: ep.product_key, price_type: ep.price_type, episode: ep.episode_key },
    synthetic,
  )
}

/** The signal's series on /uzex at its end date; null when the signal is not tied to one enterprise series. */
export function signalHref(sig: SurveillanceSignal, datasetId: string, synthetic: boolean): string | null {
  if (!sig.entity_id || !sig.product_key || !sig.price_type) return null
  return seriesPath(
    sig.entity_id,
    { dataset: datasetId, product: sig.product_key, price_type: sig.price_type, date: sig.end_date },
    synthetic,
  )
}

/** The last row of a single observed series: its date and first measure, as the API returned them. */
export function lastObservation(result: AnalyticResult | undefined): { date: string; value: unknown; unit: string | null } | null {
  const table = result?.tables?.find((t) => t.name === 'series') ?? result?.tables?.[0]
  if (!table || table.rows.length === 0) return null
  const x = table.columns.findIndex((c) => c.role === 'dimension' && (c.type === 'date' || c.type === 'datetime'))
  const y = table.columns.findIndex((c) => c.role === 'measure' && (c.type === 'decimal' || c.type === 'number'))
  if (x < 0 || y < 0) return null
  // Periods without observations are null rows (chart gaps): the last observation is the last row with a value.
  const row = table.rows.findLast((r) => r[y] !== null && r[y] !== undefined && r[y] !== '')
  return row ? { date: String(row[x]), value: row[y], unit: table.columns[y].unit ?? null } : null
}

/** ISO date `days` before `today` (calendar arithmetic, local). */
export function daysBefore(today: string, days: number): string {
  const [y, m, d] = today.split('-').map(Number)
  const date = new Date(y, m - 1, d - days)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** The dataset's names for a product key and a price type (codes when the dataset does not name them). */
export function seriesLabel(
  dataset: SurveillanceDataset,
  productKey: string | null | undefined,
  priceType?: string | null,
  /** The observation catalogue's Uzbek product label (productLabelOf), preferred over the surveillance dataset's own. */
  catalogueLabel?: string,
): string {
  const product = productKey
    ? (catalogueLabel ?? dataset.products.find((p) => p.product_key === productKey)?.label ?? productKey)
    : null
  const price = priceType ? (dataset.price_types.find((p) => p.price_type === priceType)?.label_uz ?? priceType) : null
  return [product, price].filter(Boolean).join(' · ')
}
