/**
 * The product the Monitoring map and its week strip show, from the terminal state (agreed with web): the state's
 * product_key when the map's regional dataset lists it; the dataset's default product when the state names none; and
 * `not-listed` when the state names a product the dataset lacks, so no view shows another product's values instead.
 */
import type { ObservationDatasetOut } from '../../../api/generated/contracts'
import { useTerminalState } from '../../../workspace/terminal'
import { DEFAULT_PRODUCT_ID, mapDataset, useAllDatasets, useProductDatasets } from '../api'

export type MapProduct =
  | { status: 'pending' }
  | { status: 'no-dataset' }
  | { status: 'not-listed'; dataset: ObservationDatasetOut; productKey: string }
  | { status: 'empty'; dataset: ObservationDatasetOut }
  | { status: 'ready'; dataset: ObservationDatasetOut; productKey: string }

export function useMapProduct(): MapProduct {
  const [state] = useTerminalState()
  const all = useAllDatasets()
  const defaults = useProductDatasets(DEFAULT_PRODUCT_ID)
  const dataset = mapDataset(all.data)
  if (all.isPending || defaults.isPending) return { status: 'pending' }
  if (!dataset) return { status: 'no-dataset' }
  if (state.product_key && !dataset.product_keys.some((k) => k.product_key === state.product_key)) {
    return { status: 'not-listed', dataset, productKey: state.product_key }
  }
  const productKey =
    state.product_key ??
    defaults.data?.find((d) => d.dataset_id === dataset.dataset_id)?.product_keys[0]?.product_key ??
    dataset.product_keys[0]?.product_key ??
    null
  return productKey ? { status: 'ready', dataset, productKey } : { status: 'empty', dataset }
}
