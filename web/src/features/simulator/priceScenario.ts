/**
 * One-month price scenario (directive 06, frame 5; parity with hackathonuzdec2's one-month store scenario):
 * POST /api/v1/simulation/price-scenario (market.read, nothing stored). The server computes every number:
 *   scenario = price × (1 + (s·fx + (1 − s)·local + internal) / 100),  s = import share / 100,
 * `internal` only for the chosen entity, with the optional historical-step rule. The client sends inputs, draws the
 * observed lookback (solid) and the computed result (dashed), and compares two server answers to say which rows moved.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ApiProblem, rawFetch } from '../../api/client'
import { cellOf, newShock, tableOf } from './model'
import type { components } from '../../api/generated/openapi'
import type { ChartDescriptor, ResultColumn } from '../../api/generated/contracts'
import type { TableLike } from '../../charts/buildOption'
import { formatDate } from '../../lib/format'
import type { AnalyticResult, ResultTable, ShockSpec } from './types'

export type ObservationDataset = components['schemas']['ObservationDatasetOut']

export type PriceType = 'range_min' | 'range_max' | 'retail_shelf'

/** Request body (session/simulation price-scenario; local until the API types are regenerated). */
export interface PriceScenarioRequest {
  dataset_id: string
  product_key: string
  price_type: PriceType
  as_of?: string | null
  fx_pct: number
  local_cost_pct: number
  internal_pct: number
  chosen_entity_id?: string | null
  /** null: the active parameter set's import_share */
  import_share_pct?: number | null
  use_history_threshold: boolean
}

export const PRICE_TYPE_UZ: Record<PriceType, string> = {
  range_min: 'e’lon qilingan minimal narx',
  range_max: 'e’lon qilingan maksimal narx',
  retail_shelf: 'javondagi narx',
}

export const STATUS_UZ: Record<string, string> = {
  applied: 'Hisoblandi',
  below_threshold_kept: 'Odatiy qadamdan kichik: narx o‘zgarmaydi',
  insufficient_history: 'Tarix yetarli emas (kamida 3 ta siljish kerak)',
  no_price_on_day: 'Shu kuni narx yo‘q',
}

export const priceScenarioKeys = { run: (r: PriceScenarioRequest) => ['simulation', 'price-scenario', r] as const }

/** A refused input (4xx) is an answer, not an outage: retry only server errors, twice. */
const retry = (count: number, error: unknown) => !(error instanceof ApiProblem && error.status < 500) && count < 2

const sameBase = (a: PriceScenarioRequest | undefined, b: PriceScenarioRequest | null) =>
  !!a && !!b && a.dataset_id === b.dataset_id && a.product_key === b.product_key && a.price_type === b.price_type

/**
 * The server's answer for these inputs. While the next one is computed the previous answer stays on screen, but only
 * for the same base series: another dataset, product or price type never shows the old one (one class per analysis).
 */
export function usePriceScenario(request: PriceScenarioRequest | null) {
  return useQuery({
    queryKey: priceScenarioKeys.run(request as PriceScenarioRequest),
    queryFn: async ({ signal }) => {
      const response = await rawFetch('/api/v1/simulation/price-scenario', { method: 'POST', body: JSON.stringify(request), signal })
      return (await response.json()) as AnalyticResult
    },
    enabled: request !== null,
    placeholderData: (previous, previousQuery) =>
      sameBase(previousQuery?.queryKey[2] as PriceScenarioRequest | undefined, request) ? keepPreviousData(previous) : undefined,
    retry,
  })
}

export interface EntityRow {
  entity_id: string
  base_date: string | null
  base_price: number | null
  unit: string | null
  modelled_change_pct: number | null
  scenario_price: number | null
  diff: number | null
  diff_pct: number | null
  threshold_pct: number | null
  history_moves: number | null
  status: string
  internal_applied: boolean
}

const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null)
const str = (v: unknown) => (typeof v === 'string' ? v : null)

/** Printed where a price's unit belongs but the source publishes none. */
export const NO_UNIT_UZ = 'birlik ko‘rsatilmagan'

/**
 * A unit as published, or null. The server sends the word `unknown` for prices published without a unit (uzex.uz lot
 * prices); that is no unit, as PriceChart treats lot prices, never a unit to print.
 */
export function unitOf(v: unknown): string | null {
  return typeof v === 'string' && v.trim() !== '' && v.trim().toLowerCase() !== 'unknown' ? v : null
}

/** The `entities` table as typed rows, in the server's order. */
export function entityRows(result: AnalyticResult | undefined): EntityRow[] {
  const t = tableOf(result, 'entities')
  if (!t) return []
  return t.rows.map((row) => ({
    entity_id: String(cellOf(t, row, 'entity_id')),
    base_date: str(cellOf(t, row, 'base_date')),
    base_price: num(cellOf(t, row, 'base_price')),
    unit: unitOf(cellOf(t, row, 'unit')),
    modelled_change_pct: num(cellOf(t, row, 'modelled_change_pct')),
    scenario_price: num(cellOf(t, row, 'scenario_price')),
    diff: num(cellOf(t, row, 'diff')),
    diff_pct: num(cellOf(t, row, 'diff_pct')),
    threshold_pct: num(cellOf(t, row, 'threshold_pct')),
    history_moves: num(cellOf(t, row, 'history_moves')),
    status: String(cellOf(t, row, 'status') ?? ''),
    internal_applied: cellOf(t, row, 'internal_applied') === true,
  }))
}

/** Entities whose computed result differs between two server answers (same base): what the last input change touched. */
export function changedEntities(previous: readonly EntityRow[], next: readonly EntityRow[]): Set<string> {
  const before = new Map(previous.map((r) => [r.entity_id, r]))
  const changed = new Set<string>()
  for (const r of next) {
    const p = before.get(r.entity_id)
    if (!p) continue
    if (p.scenario_price !== r.scenario_price || p.status !== r.status) changed.add(r.entity_id)
  }
  return changed
}

export interface Inputs {
  fx: number
  local: number
  internal: number
  importShare: number | null
  threshold: boolean
  entity: string | null
}

export const INPUT_LABEL_UZ: Record<Exclude<keyof Inputs, 'entity'>, string> = {
  fx: 'USD/UZS o‘zgarishi',
  local: 'Mahalliy xarajat o‘zgarishi',
  internal: 'Tanlangan sotuvchining ichki tuzatishi',
  importShare: 'Valyutaga bog‘liq xarajat ulushi',
  threshold: 'Tarixiy odatiy qadam qoidasi',
}

/** The one input that differs between two input sets, for "what changed" (null when none or several did). */
export function changedInput(a: Inputs, b: Inputs): Exclude<keyof Inputs, 'entity'> | 'entity' | null {
  const keys = (Object.keys(a) as (keyof Inputs)[]).filter((k) => a[k] !== b[k])
  return keys.length === 1 ? keys[0] : null
}

/** The chosen entity's observed series (lookback) as a two-column table: obs_date, price. */
export function lookbackTable(result: AnalyticResult | undefined): ResultTable | undefined {
  return tableOf(result, 'lookback')
}

/**
 * Prefill for the agent model, from xray-simulation's mapping ("taxminiy moslik"): the import component of
 * procurement follows USD/UZS, the domestic component and distribution follow the local cost. The operating-cost
 * component has no non-inflation target and stays unchanged; the internal adjustment has no counterpart (agents are
 * synthetic, not the observed sellers). The agent model adjusts partially and has menu costs, so its result differs.
 */
export function agentShocks(fx: number, local: number, products: string[]): ShockSpec[] {
  const shock = (target: 'usd_uzs' | 'wholesale_price' | 'fuel_transport', value: number): ShockSpec => ({
    ...newShock(target, 0, products),
    unit: 'percent_change',
    value,
  })
  const out: ShockSpec[] = []
  if (fx !== 0) out.push(shock('usd_uzs', fx))
  if (local !== 0) out.push(shock('wholesale_price', local), shock('fuel_transport', local))
  return out
}

/**
 * URL of the simulator with the agent-model prefill (read back by `prefillFromSearch`). Only the two common changes
 * travel: the agent model runs on its own virtual products (calibrated keys such as «shakar»), not on the observation
 * dataset's product keys, and its agents are not the observed sellers.
 */
export function agentModelHref(fx: number, local: number): string {
  const p = new URLSearchParams({ oldindan: 'bir-oylik', fx: String(fx), mahalliy: String(local) })
  return `/simulyator?${p}`
}

export interface AgentPrefill {
  name: string
  fx: number
  local: number
}

/** The prefill a /simulyator link carries, or null. Values outside the editor's sane range are ignored. */
export function prefillFromSearch(params: URLSearchParams): AgentPrefill | null {
  if (params.get('oldindan') !== 'bir-oylik') return null
  const raw = [params.get('fx'), params.get('mahalliy')]
  if (raw.some((v) => v === null || v.trim() === '')) return null
  const [fx, local] = raw.map(Number)
  if (!Number.isFinite(fx) || !Number.isFinite(local) || Math.abs(fx) > 100 || Math.abs(local) > 100) return null
  if (fx === 0 && local === 0) return null
  const sign = (v: number) => `${v > 0 ? '+' : ''}${v}%`
  return { name: `Bir oylik ssenariydan (taxminiy moslik): USD ${sign(fx)}, mahalliy xarajat ${sign(local)}`, fx, local }
}

/** Uzbek names of the `assumptions` table's inputs (the server sends machine names). */
export const ASSUMPTION_UZ: Record<string, string> = {
  fx_pct: 'USD/UZS o‘zgarishi',
  local_cost_pct: 'Mahalliy xarajat o‘zgarishi',
  internal_pct: 'Ichki tuzatish',
  import_share_pct: 'Valyutaga bog‘liq xarajat ulushi',
}

export const PRICE_TYPES: readonly PriceType[] = ['range_min', 'range_max', 'retail_shelf']
const BASE_CLASSES = new Set(['observed_public', 'observed_authorized', 'aggregated_observations', 'synthetic_evaluation'])

/** Datasets the scenario can start from: one price per seller per day, of an allowed class. */
export function eligibleDatasets(all: readonly ObservationDataset[], evaluation: boolean): ObservationDataset[] {
  return all.filter(
    (d) =>
      d.entity_level === 'seller' &&
      d.freq === 'day' &&
      BASE_CLASSES.has(d.data_class) &&
      (evaluation || d.data_class !== 'synthetic_evaluation') &&
      d.price_types.some((p) => (PRICE_TYPES as readonly string[]).includes(p.price_type)),
  )
}

export const AFTER_ONE_MONTH = '+1 oy (shartli)'

/** The chart's table and descriptor: one row per observed day, then the scenario's end point. Exported for tests. */
export function scenarioChart(lookback: ResultTable, row: EntityRow, entityLabel: string, observedLabel: string) {
  const points = lookback.rows
    .map((r) => ({ date: String(cellOf(lookback, r, 'obs_date')).slice(0, 10), price: cellOf(lookback, r, 'price') }))
    .filter((p): p is { date: string; price: number } => typeof p.price === 'number')
  const base = row.base_date?.slice(0, 10) ?? null
  const baseIndex = base ? points.findIndex((p) => p.date === base) : -1
  const hasScenario = baseIndex >= 0 && row.scenario_price !== null
  const unit = row.unit ?? NO_UNIT_UZ
  const columns: ResultColumn[] = [
    { name: 'day', type: 'string', role: 'dimension', label_uz: 'Kun' },
    { name: 'observed', type: 'number', role: 'measure', label_uz: `Kuzatilgan narx · ${entityLabel}`, unit },
    { name: 'scenario', type: 'number', role: 'measure', label_uz: 'Bir oylik ssenariy (hisoblangan, shartli)', unit },
  ]
  const rows: unknown[][] = points.map((p, i) => [formatDate(p.date), p.price, hasScenario && i === baseIndex ? p.price : null])
  if (hasScenario) rows.push([AFTER_ONE_MONTH, null, row.scenario_price])
  const table: TableLike = { columns, rows }
  const descriptor: ChartDescriptor = {
    protocol_version: 'chart.v1',
    chart_type: 'line',
    title: `${entityLabel}: kuzatilgan narx va bir oylik ssenariy`,
    description: `${observedLabel}: uzluksiz chiziq. ${hasScenario ? 'Bir oylik ssenariy: uzuk chiziq, hisoblangan va shartli.' : 'Ssenariy natijasi yo‘q.'}`,
    query_result_id: `price-scenario:${entityLabel}`,
    x_axis: { column: 'day', scale: 'category' },
    y_axes: [{ column: 'observed', label: 'Narx' }],
    series: [
      { y_column: 'observed', role: 'primary', kind: 'line' },
      ...(hasScenario ? [{ y_column: 'scenario', role: 'scenario' as const, kind: 'line' as const }] : []),
    ] as ChartDescriptor['series'],
    annotations: hasScenario ? [{ kind: 'vline', x: formatDate(points[baseIndex].date), label: 'Asos kuni', severity: 'info' }] : [],
  }
  return { table, descriptor, hasScenario }
}
