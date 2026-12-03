/** Which datasets the price terminal offers for the state's origin, and the selection it shows. */
import type { TerminalState } from '../../workspace/terminal/state'
import { primaryPriceType, type ObservationDatasetOut } from '../goods/model'
import { OBSERVED_FAMILY, type DataClass } from '../shared/dataClass'
import { formatPercent } from '../../lib/format'
import { changeText, directionOf, latestChange } from '../ticker/api'
import type { MarketWatchChange, MarketWatchOut, MarketWatchRow } from '../ticker/types'

/** The datasets of the state's origin: observed classes, or the synthetic sample in its own mode; never both. */
export function datasetsForOrigin(all: readonly ObservationDatasetOut[], origin: TerminalState['origin']): ObservationDatasetOut[] {
  if (origin === 'simulated') return []
  return all.filter((d) =>
    origin === 'synthetic' ? d.data_class === 'synthetic_evaluation' : OBSERVED_FAMILY.has(d.data_class as DataClass),
  )
}

/** The selection shown: the state's; with none, the first exchange dataset and its first product; null when the state names one these datasets lack. */
export function resolveSelection(pool: readonly ObservationDatasetOut[], state: TerminalState) {
  // A dataset or product another panel named is never silently replaced: without it there is no selection to show.
  const dataset = state.dataset_id
    ? pool.find((d) => d.dataset_id === state.dataset_id)
    : (pool.find((d) => d.market_type === 'exchange') ?? pool[0])
  if (!dataset) return null
  const key = state.product_key
    ? dataset.product_keys.find((k) => k.product_key === state.product_key)
    : dataset.product_keys[0]
  if (!key) return null
  const priceType =
    dataset.price_types.find((p) => p.price_type === state.price_type)?.price_type ?? primaryPriceType(dataset)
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

/** A change as shown: one that rounds to 0,00 % (the ticker's flat rule) reads «0,00%», neutral and unsigned, never «−0,00%». */
export function changeLabel(change: MarketWatchChange): string {
  return directionOf(change) === 'flat' ? formatPercent(0, 2) : changeText(change)
}

/** The read model's row of the series on the chart. */
export function rowFor(rows: readonly MarketWatchRow[], productKey: string | undefined, priceType: string | undefined) {
  return rows.find((r) => r.product_key === productKey && r.price_type === priceType) ?? null
}
