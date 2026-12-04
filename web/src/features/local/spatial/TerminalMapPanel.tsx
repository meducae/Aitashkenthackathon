/**
 * The terminal's map panel (directive 11 11.SYNC): web mounts it lazily in TerminalLayout's dock. No props: it reads
 * and writes the terminal state only (decision 62). It shows the region map of the registry layer the state names
 * (`layer`) for the state's product (`product_key`) and frame; a region chosen here is the region of every view, and a
 * region chosen there is highlighted here. Without a product, or for a product or data source the map's dataset does
 * not have, a labelled empty state, never another product's values.
 */
import { EmptyState, Skeleton } from '../../../design-system/components'
import { useTerminalState } from '../../../workspace/terminal'
import { mapDataset, useAllDatasets, useRegionPriceType } from '../api'
import { linkText } from '../format'
import { RegionLayerMap } from './RegionLayerMap'

export default function TerminalMapPanel() {
  const [state] = useTerminalState()
  const all = useAllDatasets()
  const dataset = mapDataset(all.data)
  const region = useRegionPriceType(dataset, state.product_key)
  if (!state.product_key) {
    return <EmptyState icon="location" title="Mahsulot tanlanmagan" description="Hududlar xaritasi tanlangan mahsulot bo‘yicha ko‘rsatiladi." />
  }
  if (all.isPending || region.pending) return <Skeleton shape="block" height="22rem" />
  if (!dataset || (state.dataset_id && state.dataset_id !== dataset.dataset_id)) {
    return <EmptyState icon="location" title="Tanlangan manbada hudud narxlari yo‘q" description="Xarita boshqa manba qiymatlarini uning o‘rniga ko‘rsatmaydi." />
  }
  if (!dataset.product_keys.some((k) => k.product_key === state.product_key)) {
    return (
      <EmptyState
        icon="location"
        title="Bu mahsulotning hudud narxlari yo‘q"
        description={`«${linkText(state.product_key)}» mahsuloti «${dataset.label}» to‘plamida yo‘q: xarita boshqa mahsulotni ko‘rsatmaydi.`}
      />
    )
  }
  return (
    <RegionLayerMap
      query={{ datasetId: dataset.dataset_id, productKey: state.product_key, productId: state.product_id, frame: state.frame, priceType: region.priceType }}
      title="Hududlar xaritasi"
      dataClass={dataset.data_class}
      tableLayout="below"
    />
  )
}
