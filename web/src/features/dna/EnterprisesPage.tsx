/**
 * Korxonalar va Market DNA (/korxonalar): resolves the dataset and product in view and opens the first unit with its
 * own price rows, so the workspace always shows a unit (decision 53: with no observed seller data the labelled
 * synthetic sample stands in, never mixed). The rail and the unit's profile live on /korxonalar/:entityId.
 */
import { useEffect } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { EmptyState, ErrorState, Link, PageHeader, Skeleton } from '../../design-system/components'
import { PageGrid, Region } from '../../design-system/layout'
import { isNoSnapshot, useObservationDatasets, useUnits } from './api'
import { inDistrict, noProfileReason, resolveMode, scopeHref, tableRecords, unitHref } from './model'
import { UnitRail } from './UnitRail'
import styles from './DnaPage.module.css'

export default function EnterprisesPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const datasetsQ = useObservationDatasets()
  const mode = resolveMode(datasetsQ.data ?? [], params.get('eval') === '1')
  // A link that names a dataset or a product is honoured: never a silent switch to another (directive 14 §9).
  const asked = params.get('dataset')
  const askedProduct = params.get('product')
  const dataset = asked ? mode.datasets.find((d) => d.dataset_id === asked) : mode.datasets[0]
  const product = dataset
    ? askedProduct
      ? dataset.product_keys.find((k) => k.product_key === askedProduct)
      : dataset.product_keys[0]
    : undefined
  const unitsQ = useUnits(dataset?.dataset_id ?? null, product?.product_key ?? null)
  const district = params.get('district')
  const first = inDistrict(tableRecords(unitsQ.data, 'units'), district)[0]

  useEffect(() => {
    document.title = 'Korxonalar va Market DNA'
  }, [])

  const header = <PageHeader title="Korxonalar va Market DNA" />
  if (datasetsQ.isPending || (dataset && product && unitsQ.isPending)) {
    return (
      <div className={styles.page} role="status" aria-label="Birliklar yuklanmoqda">
        {header}
        <Skeleton shape="block" height="12rem" />
      </div>
    )
  }
  if (datasetsQ.isError) {
    return (
      <div className={styles.page}>
        {header}
        {isNoSnapshot(datasetsQ.error) ? (
          <EmptyState icon="layer" title="Tahliliy snapshot hali qurilmagan" description={problemMessage(datasetsQ.error)} />
        ) : (
          <ErrorState
            title="Maʼlumotlar to‘plamlari yuklanmadi"
            description={problemMessage(datasetsQ.error)}
            onRetry={() => datasetsQ.refetch()}
            isRetrying={datasetsQ.isFetching}
          />
        )}
      </div>
    )
  }
  const sellers = <Link href={scopeHref({ dataset: null, product: null, eval: mode.synthetic })}>Sotuvchi narxlari bo‘yicha birliklar</Link>
  if (asked && !dataset) {
    const named = (datasetsQ.data ?? []).find((d) => d.dataset_id === asked)
    const productLabel = named?.product_keys.find((k) => k.product_key === askedProduct)?.label ?? null
    return (
      <div className={styles.page}>
        {header}
        <EmptyState
          icon="layer"
          title={named ? 'Bu tovar uchun Market DNA profili yo‘q' : 'Maʼlumotlar to‘plami topilmadi'}
          description={noProfileReason(named, asked, productLabel)}
          action={sellers}
        />
      </div>
    )
  }
  if (dataset && askedProduct && !product) {
    return (
      <div className={styles.page}>
        {header}
        <EmptyState
          icon="layer"
          title="Bu tovar uchun Market DNA profili yo‘q"
          description={`«${dataset.label}» to‘plamida bu tovarning narx qatori yo‘q.`}
          action={
            <Link href={scopeHref({ dataset: dataset.dataset_id, product: null, eval: mode.synthetic })}>
              Shu to‘plamdagi tovarlar
            </Link>
          }
        />
      </div>
    )
  }
  if (!dataset || !product) {
    return (
      <div className={styles.page}>
        {header}
        <EmptyState icon="layer" title="Sotuvchi darajasidagi narx to‘plami yo‘q" description="Snapshotda na kuzatilgan, na namuna sotuvchi narxlari bor." />
      </div>
    )
  }
  if (first) {
    return (
      <Navigate replace to={unitHref(String(first.entity_id), dataset.dataset_id, product.product_key, mode.synthetic, district)} />
    )
  }
  return (
    <div className={styles.page}>
      {header}
      <PageGrid>
        <Region span={3}>
          <UnitRail
            mode={mode}
            dataset={dataset}
            product={product}
            unitsQ={unitsQ}
            selected={null}
            district={district}
            onScope={(s) => navigate(scopeHref(s))}
          />
        </Region>
        <Region span={9}>
          <EmptyState
            icon="layer"
            headingLevel={2}
            title={district ? `${district} tumanida o‘z narx qatori bor birlik yo‘q` : 'Bu mahsulotda o‘z narx qatori bor birlik yo‘q'}
            description={district ? 'Boshqa tumanni yoki barcha tumanlarni tanlang.' : 'Faqat o‘rtacha (agregat) qatorlar bor: boshqa mahsulotni tanlang.'}
          />
        </Region>
      </PageGrid>
    </div>
  )
}
