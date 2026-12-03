/**
 * A registry product's observed price series, split by market side: wholesale and exchange beside retail, each series in
 * its own card with its own axis (retail and exchange never share one). Shared by the registry entry page (/tovarlar/:id)
 * and the command center (/monitoring), so both read the same series the same way. `stacked` keeps the sides in one
 * column for a narrow region.
 */
import { problemMessage } from '../../api/client'
import { ErrorState, Skeleton } from '../../design-system/components'
import { useObservationDatasets } from './api'
import { marketSide, shownInMode } from './model'
import { ProductSeries } from './ProductSeries'
import styles from './GoodsPage.module.css'

export function ProductDynamics({
  productId,
  synthetic,
  stacked = false,
  compact = false,
}: {
  productId: string
  synthetic: boolean
  stacked?: boolean
  /** Shorter cards for the command center (ProductSeries compact). */
  compact?: boolean
}) {
  const datasetsQ = useObservationDatasets(productId)
  if (datasetsQ.isPending) return <Skeleton shape="block" height="16rem" />
  if (datasetsQ.isError) {
    return (
      <ErrorState
        headingLevel={3}
        title="Narx qatorlari ro‘yxati yuklanmadi"
        description={problemMessage(datasetsQ.error)}
        onRetry={() => datasetsQ.refetch()}
        isRetrying={datasetsQ.isFetching}
      />
    )
  }
  const datasets = datasetsQ.data.filter((d) => shownInMode(d.data_class, synthetic))
  const sides = [
    { id: 'wholesale', title: 'Ulgurji va birja', items: datasets.filter((d) => marketSide(d) === 'wholesale') },
    { id: 'retail', title: 'Chakana', items: datasets.filter((d) => marketSide(d) === 'retail') },
  ]
  return (
    <div className={styles.sides} data-stacked={stacked || undefined}>
      {sides.map((side) => (
        <section key={side.id} className={styles.side} aria-labelledby={`side-${productId}-${side.id}`}>
          <h3 id={`side-${productId}-${side.id}`} className={styles.subTitle}>
            {side.title}
          </h3>
          {side.items.length ? (
            side.items.map((d) => <ProductSeries key={d.dataset_id} dataset={d} compact={compact} />)
          ) : (
            <p className={styles.muted}>Bu tomonda kuzatilgan narx qatori yo‘q.</p>
          )}
        </section>
      ))}
    </div>
  )
}
