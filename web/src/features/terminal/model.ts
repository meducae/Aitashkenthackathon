/** Which datasets the price terminal offers for the state's origin, and the selection it shows. */
import type { TerminalState } from '../../workspace/terminal/state'
import { primaryPriceType, type ObservationDatasetOut } from '../goods/model'
import { OBSERVED_FAMILY, type DataClass } from '../shared/dataClass'

/** The datasets of the state's origin: observed classes, or the synthetic sample in its own mode; never both. */
export function datasetsForOrigin(all: readonly ObservationDatasetOut[], origin: TerminalState['origin']): ObservationDatasetOut[] {
  if (origin === 'simulated') return []
  return all.filter((d) =>
    origin === 'synthetic' ? d.data_class === 'synthetic_evaluation' : OBSERVED_FAMILY.has(d.data_class as DataClass),
  )
}

/** The selection shown: the state's when the datasets offer it, else the first exchange dataset, its first product. */
export function resolveSelection(pool: readonly ObservationDatasetOut[], state: TerminalState) {
  const dataset =
    pool.find((d) => d.dataset_id === state.dataset_id) ?? pool.find((d) => d.market_type === 'exchange') ?? pool[0]
  if (!dataset) return null
  const key = dataset.product_keys.find((k) => k.product_key === state.product_key) ?? dataset.product_keys[0]
  const priceType =
    dataset.price_types.find((p) => p.price_type === state.price_type)?.price_type ?? primaryPriceType(dataset)
  return { dataset, key, priceType }
}
