/** Which datasets the price terminal offers for the state's origin, and the selection it shows. */
import type { TerminalState } from '../../workspace/terminal/state'
import { primaryPriceType, type ObservationDatasetOut } from '../goods/model'
import { productIdOf } from '../local/model'
import { DEFAULT_PRODUCT_ID, regionalSource } from '../monitoring/regions'
import { OBSERVED_FAMILY, type DataClass } from '../shared/dataClass'
import { directionOf, latestChange } from '../ticker/api'
import type { MarketWatchChange, MarketWatchOut, MarketWatchRow } from '../ticker/types'

/** The datasets of the state's origin: observed classes, or the synthetic sample in its own mode; never both. */
export function datasetsForOrigin(all: readonly ObservationDatasetOut[], origin: TerminalState['origin']): ObservationDatasetOut[] {
  if (origin === 'simulated') return []
  return all.filter((d) =>
    origin === 'synthetic' ? d.data_class === 'synthetic_evaluation' : OBSERVED_FAMILY.has(d.data_class as DataClass),
  )
}

/** The worked example's product in a dataset: sugar (the product /monitoring opens on), when the dataset carries it. */
export function openingKey(dataset: ObservationDatasetOut) {
  return dataset.product_keys.find((k) => productIdOf(k.product_key) === DEFAULT_PRODUCT_ID)
}

/** With no dataset named: /monitoring's regional dataset (narx.stat.uz) when it carries sugar, else the first exchange one. */
function openingDataset(pool: readonly ObservationDatasetOut[]) {
  const regional = regionalSource(pool)?.dataset
  return regional && openingKey(regional) ? regional : (pool.find((d) => d.market_type === 'exchange') ?? pool[0])
}

/** A series to open on when the dataset has no sugar: its largest move. */
export interface PreferredSeries {
  product_key: string
  price_type: string
}

/**
 * The selection shown: the state's. With none, the worked example (sugar, see `openingDataset`), else `preferred` (the
 * dataset's largest move), else its first product. Null when the state names one these datasets lack.
 */
export function resolveSelection(pool: readonly ObservationDatasetOut[], state: TerminalState, preferred?: PreferredSeries | null) {
  // A dataset or product another panel named is never silently replaced: without it there is no selection to show.
  const dataset = state.dataset_id ? pool.find((d) => d.dataset_id === state.dataset_id) : openingDataset(pool)
  if (!dataset) return null
  const opening = state.product_key ? undefined : openingKey(dataset)
  const mover =
    state.product_key || opening ? undefined : dataset.product_keys.find((k) => k.product_key === preferred?.product_key)
  const key = state.product_key
    ? dataset.product_keys.find((k) => k.product_key === state.product_key)
    : (opening ?? mover ?? dataset.product_keys[0])
  if (!key) return null
  const wantedType = mover && !state.price_type ? preferred?.price_type : state.price_type
  const priceType = dataset.price_types.find((p) => p.price_type === wantedType)?.price_type ?? primaryPriceType(dataset)
  return { dataset, key, priceType }
}

/** The dataset's rows in the market read model; its national rows when it has them (regional rows are the map's). */
export function datasetRows(out: MarketWatchOut | undefined, datasetId: string | undefined): MarketWatchRow[] {
  if (!out || !datasetId) return []
  const rows = (out.groups ?? []).flatMap((g) => g.rows).filter((r) => r.dataset_id === datasetId)
  const national = rows.filter((r) => r.region == null && r.district == null)
  return national.length > 0 ? national : rows
}

export interface Mover {
  row: MarketWatchRow
  change: MarketWatchChange
  direction: 'up' | 'down'
}

/** The largest rises and falls: each row's latest comparable change as the server computed it, `n` of each. */
export function topMovers(rows: readonly MarketWatchRow[], n = 3): { rises: Mover[]; falls: Mover[] } {
  const movers = rows.flatMap((row): Mover[] => {
    const change = latestChange(row)
    const direction = change ? directionOf(change) : null
    return change && (direction === 'up' || direction === 'down') ? [{ row, change, direction }] : []
  })
  const pct = (m: Mover) => m.change.pct_change ?? 0
  return {
    rises: movers.filter((m) => m.direction === 'up').sort((a, b) => pct(b) - pct(a)).slice(0, n),
    falls: movers.filter((m) => m.direction === 'down').sort((a, b) => pct(a) - pct(b)).slice(0, n),
  }
}

/** The largest move of either sign (the first rise or fall by size), so the terminal never opens on a flat series. */
export function largestMove({ rises, falls }: { rises: readonly Mover[]; falls: readonly Mover[] }): PreferredSeries | null {
  const size = (m: Mover | undefined) => Math.abs(m?.change.pct_change ?? 0)
  const top = size(rises[0]) >= size(falls[0]) ? (rises[0] ?? falls[0]) : falls[0]
  return top ? { product_key: top.row.product_key, price_type: top.row.price_type } : null
}

/**
 * The unit a row's price is in, as the read model states it (price_unit_label: «so‘m/kg»); `unit` is the physical unit
 * alone («kg») and never a price unit. A lot price without one says so rather than guessing.
 */
export function priceUnitText(row: Pick<MarketWatchRow, 'price_unit_label'>): string {
  return row.price_unit_label ?? 'so‘m (birlik ko‘rsatilmagan)'
}

/** The read model's row of the series on the chart. */
export function rowFor(rows: readonly MarketWatchRow[], productKey: string | undefined, priceType: string | undefined) {
  return rows.find((r) => r.product_key === productKey && r.price_type === priceType) ?? null
}
