/**
 * The command center's market view of one product (README decision 35): its price in every region for the latest
 * week (the national heat map with its ranked table) and its price series on each market side, exchange and wholesale
 * beside retail, each on its own axis. Observed data only: narx.stat.uz regional prices, UZEX weekly quotes and SIAT
 * city prices. The product is chosen here and kept in the URL; a link to a product the dataset does not have is rewritten
 * to the product shown, with a notice naming both (the URL is the record of what was looked at).
 */
import { useEffect, useEffectEvent, useState } from 'react'
import { problemMessage } from '../../api/client'
import { Disclosure, ErrorState, Notice, Select, Skeleton } from '../../design-system/components'
import { Panel, Region } from '../../design-system/layout'
import { formatDate } from '../../lib/format'
import { ProductDynamics } from '../goods/ProductDynamics'
import { useRegionPriceType } from '../local/api'
import { RegionMap } from '../local/RegionMap'
import { productIdOf } from '../local/model'
import { ResultLimitations } from '../shared/ResultLimitations'
import { useObservationCatalogue, useRegions } from './api'
import { pickProductKey, regionalSource, regionView } from './regions'
import styles from './MonitoringPage.module.css'

export interface MarketPanelsProps {
  /** The product key in the URL; null opens the default product. */
  productKey: string | null
  onProductChange: (productKey: string) => void
  /** Its own product select; off where the page's selection row already chooses the product (/monitoring). */
  productSelect?: boolean
}

export function MarketPanels({ productKey, onProductChange, productSelect = true }: MarketPanelsProps) {
  const catalogueQ = useObservationCatalogue()
  const source = regionalSource(catalogueQ.data ?? [])
  const key = source ? pickProductKey(source.dataset, productKey) : undefined
  // A product key in the link that this dataset does not offer: the map shows `key` instead.
  const missing = source && key && productKey && productKey !== key.product_key ? productKey : null
  const [replaced, setReplaced] = useState<string | null>(null)
  if (missing && replaced !== missing) setReplaced(missing)
  const rewrite = useEffectEvent((shown: string) => onProductChange(shown))
  useEffect(() => {
    if (missing && key) rewrite(key.product_key)
  }, [missing, key])
  // The product's own region price type: a product published by district only is never asked for region rows (no 422).
  const own = useRegionPriceType(source?.dataset, key?.product_key ?? null)
  const regionsQ = useRegions(
    source && key && own.priceType ? { dataset_id: source.dataset.dataset_id, product_key: key.product_key, price_type: own.priceType } : null,
  )

  if (catalogueQ.isPending) {
    return (
      <Region span={12}>
        <Skeleton shape="block" height="30rem" />
      </Region>
    )
  }
  if (catalogueQ.isError) {
    return (
      <Region span={12}>
        <ErrorState
          title="Narx to‘plamlari yuklanmadi"
          description={problemMessage(catalogueQ.error)}
          onRetry={() => catalogueQ.refetch()}
          isRetrying={catalogueQ.isFetching}
        />
      </Region>
    )
  }
  // A snapshot without a regional price dataset has no map to show; the rest of the command center stands alone.
  if (!source || !key) return null

  const options = [...source.dataset.product_keys]
    .sort((a, b) => a.label.localeCompare(b.label, 'uz'))
    .map((k) => ({ id: k.product_key, label: k.label, description: k.spec_label ?? undefined }))
  const result = regionsQ.data
  const view = result?.eligibility.eligible ? regionView(result) : null
  const productId = productIdOf(key.product_key)
  // The source's own name when the label is a transliteration or a catalogue name (README decision 41).
  const sourceName = key.source_label && key.source_label !== key.label ? key.source_label : null

  let map: React.ReactNode
  if (!own.pending && !own.priceType) {
    map = (
      <Notice tone="info" title="Faqat tuman darajasida">
        Manba bu mahsulotni hududlar bo‘yicha emas, faqat tumanlar bo‘yicha e’lon qiladi: hududlar xaritasi yo‘q.
      </Notice>
    )
  } else if (own.pending || regionsQ.isPending) {
    map = <Skeleton shape="block" height="26rem" />
  } else if (regionsQ.isError && !result) {
    map = (
      <ErrorState
        headingLevel={3}
        title="Hududlar bo‘yicha narxlar yuklanmadi"
        description={problemMessage(regionsQ.error)}
        onRetry={() => regionsQ.refetch()}
        isRetrying={regionsQ.isFetching}
      />
    )
  } else if (result && !view) {
    map = (
      <Notice tone="info" title="Bu tovar uchun hududlar xaritasi hisoblanmadi">
        {(result.eligibility.reasons ?? []).join(' ') || 'Tahlil shartlari bajarilmadi.'}
      </Notice>
    )
  } else if (result && view) {
    const updating = regionsQ.isPlaceholderData
    map = (
      <div className={styles.updatable} data-updating={updating || undefined} aria-busy={updating || undefined}>
        <RegionMap
          values={view.values}
          title={view.period ? `${key.label} · ${formatDate(view.period)}` : key.label}
          legend={{ label: view.valueLabel, unit: view.unit }}
          dataClass={result.context.provenance}
          tableLayout="side"
        />
      </div>
    )
  }

  return (
    <>
      <Region span={productId ? 5 : 12}>
        <Panel
          title={`Hududlar bo‘yicha narx: ${key.label}`}
          meta={
            view?.period
              ? `${formatDate(view.period)} haftasi${view.previousPeriod ? ` · o‘zgarish ${formatDate(view.previousPeriod)} ga nisbatan` : ''}`
              : undefined
          }
          actions={
            productSelect && (
            <Select
              label="Tovar"
              options={options}
              selectedKey={key.product_key}
              onSelectionChange={(k) => {
                if (k === null) return
                setReplaced(null)
                onProductChange(String(k))
              }}
              className={styles.productSelect}
            />
            )
          }
          footer={
            result ? (
              <>
                Manba: {result.context.dataset_label}
                {sourceName ? ` · manbada: «${sourceName}»` : ''}
              </>
            ) : undefined
          }
        >
          {replaced && (
            <Notice tone="info" title="Havoladagi mahsulot bu to‘plamda yo‘q">
              <code>{replaced}</code> o‘rniga {key.label} ko‘rsatilmoqda; havola shunga yangilandi.
            </Notice>
          )}
          {map}
          <ResultLimitations result={result} />
          {result && (
            <Disclosure title="Usul" headingLevel={3}>
              <p className={styles.muted}>{result.method.description_uz}</p>
            </Disclosure>
          )}
        </Panel>
      </Region>
      {productId && (
        <Region span={7}>
          <Panel
            level="secondary"
            title={`Narx dinamikasi: ${key.label}`}
            meta="Birja va chakana alohida, har biri o‘z o‘qida"
          >
            <ProductDynamics productId={productId} synthetic={false} compact />
          </Panel>
        </Region>
      )}
    </>
  )
}
