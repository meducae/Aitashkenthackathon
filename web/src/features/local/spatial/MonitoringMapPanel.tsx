/**
 * The regional market map for /monitoring (directive 09 §15, "actual regional market map"): the observed price change
 * of the newest week by region, from the stat agency's own region rows (the registry's data.price_change: red for a
 * fall, amber for zero, green for a rise), ranked beside the map. A region opens /hududlar on that region with the
 * change layer. The product is the terminal state's when the map's dataset has it, else the dataset's default one; the
 * title names it. Mount it lazily, inside Suspense: `LazyMonitoringMapPanel` (LazyMonitoringMapPanel.ts).
 */
import { useMemo } from 'react'
import { Link, useNavigate } from 'react-router'
import type { ObservationDatasetOut } from '../../../api/generated/contracts'
import { EmptyState, Skeleton } from '../../../design-system/components'
import { useTerminalState } from '../../../workspace/terminal'
import { DEFAULT_PRODUCT_ID, mapDataset, regionPriceType, useAllDatasets, useProductDatasets } from '../api'
import { RegionMap, type RegionValue } from '../RegionMap'
import { PRICE_CHANGE_LAYER } from './layers/data'
import type { LayerQuery } from './layers/types'
import localStyles from '../Local.module.css'

/** /hududlar with the change layer, on the product and (when given) a region. */
// eslint-disable-next-line react-refresh/only-export-components -- a link builder the test shares
export function hududlarHref(productKey: string, region: string | null): string {
  const query = new URLSearchParams({ product_key: productKey })
  if (region) query.set('region', region)
  query.set('layer', PRICE_CHANGE_LAYER.id)
  return `/hududlar?${query.toString()}`
}

export default function MonitoringMapPanel() {
  const [state] = useTerminalState()
  const all = useAllDatasets()
  const defaults = useProductDatasets(DEFAULT_PRODUCT_ID)
  const dataset = mapDataset(all.data)
  if (all.isPending || defaults.isPending) return <Skeleton shape="block" height="22rem" />
  if (!dataset) {
    return <EmptyState icon="location" title="Hudud narxlari to‘plami yo‘q" description="Hududiy bozor xaritasi uchun kuzatuv to‘plami topilmadi." />
  }
  const own = state.product_key && dataset.product_keys.some((k) => k.product_key === state.product_key) ? state.product_key : null
  const productKey =
    own ??
    defaults.data?.find((d) => d.dataset_id === dataset.dataset_id)?.product_keys[0]?.product_key ??
    dataset.product_keys[0]?.product_key ??
    null
  if (!productKey) return <EmptyState icon="location" title="Bu to‘plamda mahsulot yo‘q" description="Kuzatuvlar so‘ralmadi." />
  const label = dataset.product_keys.find((k) => k.product_key === productKey)?.label.split(' · ')[0] ?? productKey
  return <ChangeMap dataset={dataset} productKey={productKey} label={label} selected={state.region} />
}

interface ChangeMapProps {
  dataset: ObservationDatasetOut
  productKey: string
  label: string
  selected: string | null
}

function ChangeMap({ dataset, productKey, label, selected }: ChangeMapProps) {
  const navigate = useNavigate()
  const query: LayerQuery = {
    resolution: 'region',
    region: null,
    datasetId: dataset.dataset_id,
    productKey,
    productId: null,
    frame: null,
    priceType: regionPriceType(dataset),
  }
  const shown = PRICE_CHANGE_LAYER.useValues(query)
  const values = useMemo(() => {
    const out = new Map<string, RegionValue>()
    for (const [soato, v] of shown.values) out.set(soato, { value: v.value, text: v.text })
    return out
  }, [shown.values])
  if (shown.status === 'pending') return <Skeleton shape="block" height="22rem" />
  return (
    <div>
      {shown.status !== 'ready' ? (
        <p className={localStyles.caption}>
          {PRICE_CHANGE_LAYER.title}: {shown.reason}
        </p>
      ) : null}
      <RegionMap
        values={values}
        title={`${label} · narx o‘zgarishi${shown.period ? ` · ${shown.period}` : ''}`}
        legend={{ label: PRICE_CHANGE_LAYER.title, unit: shown.unit ?? undefined }}
        selected={selected}
        onSelect={(soato) => navigate(hududlarHref(productKey, soato))}
        dataClass={shown.dataClass ?? dataset.data_class}
        tableLayout="side"
        selectWithoutValue
        scale="diverging"
        missingLabel={PRICE_CHANGE_LAYER.missing.label}
        notes={[PRICE_CHANGE_LAYER.method]}
        changeColumn={false}
      />
      <p className={localStyles.caption}>
        <Link to={hududlarHref(productKey, null)}>Hududlar va tumanlar bo‘yicha batafsil</Link>
      </p>
    </div>
  )
}
