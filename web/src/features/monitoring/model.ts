/**
 * Presentation model of the Monitoring Center (/monitoring). Every figure comes from the surveillance, observations,
 * sources and regulatory APIs; this module only picks datasets, builds links and reads the last row of a series.
 */
import type { AnalyticResult } from '../../api/generated/contracts'
import type { BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import { eligibleDatasets } from '../uzex/filters'
import type { Episode, SurveillanceDataset, SurveillanceSignal } from '../uzex/types'

export interface MonitoringParams {
  /** Surveillance dataset of the events and episodes panels; null: the first eligible one. */
  dataset: string | null
  /** The organizer's synthetic sample on purpose (eval=1), even where observed data exists. */
  synthetic: boolean
  /** Product key of the market panels (map and series); null: the default product. */
  product: string | null
}

const ID = /^[\w.:-]{1,128}$/
const PRODUCT_KEY = /^[a-z0-9_]+~[0-9a-f]{8}$/

export function parseMonitoringParams(params: URLSearchParams): MonitoringParams {
  const dataset = params.get('dataset')
  const product = params.get('product')
  return {
    dataset: dataset && ID.test(dataset) ? dataset : null,
    synthetic: params.get('eval') === '1',
    product: product && PRODUCT_KEY.test(product) ? product : null,
  }
}

export function toMonitoringParams(p: MonitoringParams): URLSearchParams {
  const out = new URLSearchParams()
  if (p.dataset) out.set('dataset', p.dataset)
  if (p.synthetic) out.set('eval', '1')
  if (p.product) out.set('product', p.product)
  return out
}

/**
 * The surveillance datasets the panels may use (README decision 53): the observed ones; without any, or on purpose
 * with eval=1, the organizer's synthetic sample as labelled demo data. Never both.
 */
export function surveillancePool(all: readonly SurveillanceDataset[], synthetic: boolean): { pool: SurveillanceDataset[]; demo: boolean } {
  const observed = eligibleDatasets(all, false)
  const demo = synthetic || observed.length === 0
  return { pool: demo ? eligibleDatasets(all, true) : observed, demo }
}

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
export function seriesLabel(dataset: SurveillanceDataset, productKey: string | null | undefined, priceType?: string | null): string {
  const product = productKey ? (dataset.products.find((p) => p.product_key === productKey)?.label ?? productKey) : null
  const price = priceType ? (dataset.price_types.find((p) => p.price_type === priceType)?.label_uz ?? priceType) : null
  return [product, price].filter(Boolean).join(' · ')
}
