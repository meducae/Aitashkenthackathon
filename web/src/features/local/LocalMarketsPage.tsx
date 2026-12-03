/**
 * Mahalliy bozorlar (/hududlar), directive 06 «Narx nazorati» and directive 09 §11: where, which product, which price,
 * how much it changed between which two observed dates, and which source line proves it, from the republic down to a
 * district (NARX-NAZORATI §12). Every view reads one selection (selection.ts); the level follows from it (levels.ts).
 * Data: observed datasets of the current snapshot only.
 */
import { useEffect, useMemo, useRef, type ReactNode } from 'react'
import { problemMessage } from '../../api/client'
import { Breadcrumbs, Button, EmptyState, ErrorState, Notice, PageHeader, Select, Skeleton } from '../../design-system/components'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { DATA_CLASS_LABELS_UZ } from '../shared/dataClass'
import { AsOf, StaleNotice } from '../shared/AsOf'
import { freshnessOf, useFreshness } from '../shared/sourcesApi'
import { DEFAULT_PRODUCT_ID, mapDataset, regionPriceType, useAllDatasets, useDistrictObservations, useProductDatasets, useRegionObservations } from './api'
import { linkText } from './format'
import { placeLines, resolveLevel } from './levels'
import { latestDay } from './model'
import { RegionLevel } from './RegionLevel'
import { RepublicLevel } from './RepublicLevel'
import { toLocalParams, useLocalSelection, type LocalSelection, type RejectedSelection } from './selection'
import styles from './Local.module.css'

/** A link to another level that keeps the product, the week, `eval` and any rejected product or week. */
function levelHref(selection: LocalSelection, rejected: RejectedSelection, region: string | null): string {
  const qs = toLocalParams({ ...selection, region, soato: null }, { ...rejected, region: null, soato: null }).toString()
  return qs ? `/hududlar?${qs}` : '/hududlar'
}

export default function LocalMarketsPage() {
  const [selection, update, rejected] = useLocalSelection()

  useEffect(() => {
    document.title = 'Mahalliy bozorlar'
  }, [])

  const all = useAllDatasets()
  const dataset = mapDataset(all.data) ?? undefined
  const defaults = useProductDatasets(DEFAULT_PRODUCT_ID)
  const defaultKey = defaults.data?.find((d) => d.dataset_id === dataset?.dataset_id)?.product_keys[0]?.product_key ?? null
  // A product named in the link that is malformed or that this dataset does not have is said so, never replaced by
  // another product.
  const missingProduct =
    rejected.productKey ??
    (selection.productKey && dataset && !dataset.product_keys.some((k) => k.product_key === selection.productKey) ? selection.productKey : null)
  const productKey = missingProduct
    ? null
    : (selection.productKey ?? defaultKey ?? (defaults.isPending ? null : (dataset?.product_keys[0]?.product_key ?? null)))
  const product = dataset?.product_keys.find((k) => k.product_key === productKey)
  // The dataset lists no product: nothing to ask for (the query stays disabled, so say so).
  const nothingToShow = Boolean(dataset) && !missingProduct && !defaults.isPending && !productKey

  const view = useMemo(
    () => resolveLevel({ region: selection.region, soato: selection.soato }, { region: rejected.region, soato: rejected.soato }),
    [selection.region, selection.soato, rejected.region, rejected.soato],
  )
  const lines = useMemo(() => placeLines(view), [view])
  // Opening a region, a breadcrumb or Back removes the control that was used: focus then moves to the level shown, so
  // keyboard and screen reader users stay where they were instead of at the top of the document.
  const levelKey = view.region?.soato ?? ''
  const levelRef = useRef<HTMLElement>(null)
  const shownLevel = useRef(levelKey)
  useEffect(() => {
    if (shownLevel.current === levelKey) return
    shownLevel.current = levelKey
    const active = document.activeElement
    if (!active || active === document.body) levelRef.current?.focus()
  }, [levelKey])
  const freshness = freshnessOf(useFreshness().data, dataset?.dataset_id)
  // The header's day: the newest observed day of what the level shows (the levels' own queries, read from the cache).
  const districtRows = useDistrictObservations(dataset?.dataset_id ?? null, productKey, view.region?.regionId ?? null)
  const newestRegions = useRegionObservations(dataset?.dataset_id ?? null, productKey, view.region ? null : regionPriceType(dataset), null)
  const asOf = view.region
    ? latestDay((districtRows.data?.rows ?? []).map((r) => ({ period: r.period, day: r.sourceDate })))
    : latestDay((newestRegions.data?.rows ?? []).map((r) => ({ period: newestRegions.data?.period ?? '', day: r.sourceDay })))
  const productLabel = product?.spec_label ?? product?.label ?? 'Mahsulot'
  const shortProduct = product?.label.split(' · ')[0] ?? productLabel

  const crumbs = view.region
    ? [
        { label: 'O‘zbekiston', href: levelHref(selection, rejected, null) },
        view.district
          ? { label: view.region.statName, href: levelHref(selection, rejected, view.region.soato) }
          : { label: view.region.statName },
        ...(view.district ? [{ label: view.district.statName }] : []),
      ]
    : null

  const header = (
    <PageHeader
      title="Mahalliy bozorlar"
      description="Hudud va tumanlardagi chakana narxlar: qayerda, qaysi mahsulot, qaysi ikki kuzatuv orasida qancha o‘zgargan va qaysi manba satridan olingan."
      breadcrumbs={crumbs ? <Breadcrumbs items={crumbs} /> : undefined}
      meta={
        dataset ? (
          <span className={styles.headerMeta}>
            <DataClassBadge value={dataset.data_class} size="sm" />
            <span>{dataset.label}</span>
            {asOf ? <AsOf date={asOf} freshness={freshness} /> : null}
            <SourceLink url={dataset.source_url} />
          </span>
        ) : null
      }
    />
  )

  const syntheticNotice = selection.synthetic ? (
    <Notice tone="warning" live="off" title={`${DATA_CLASS_LABELS_UZ.synthetic_evaluation} rejimi`}>
      Sintetik do‘konlar va ularning narxlari bu sahifada yo‘q: bu yerda faqat kuzatilgan narxlar ko‘rsatiladi va ular sintetik
      ma’lumot bilan aralashtirilmaydi.
    </Notice>
  ) : null

  const head = (headline: ReactNode) =>
    dataset ? (
      <>
        <div className={styles.toolbar}>
          <Select
            label="Mahsulot"
            options={dataset.product_keys.map((k) => ({ id: k.product_key, label: k.label }))}
            selectedKey={productKey}
            onSelectionChange={(key) => update({ productKey: String(key) })}
            className={styles.productSelect}
          />
          <p className={styles.headline} aria-live="polite">
            {headline}
          </p>
        </div>
        <NonObservedNotice value={dataset.data_class} datasetLabel={dataset.label} />
        <StaleNotice freshness={freshness} label={dataset.label} />
      </>
    ) : null

  let body: ReactNode
  if (all.isPending) {
    body = <Skeleton shape="block" height="28rem" />
  } else if (all.isError) {
    body = <ErrorState title="Ma’lumotlar to‘plamlari yuklanmadi" description={problemMessage(all.error)} onRetry={() => all.refetch()} isRetrying={all.isFetching} />
  } else if (!dataset) {
    body = (
      <EmptyState
        icon="location"
        title="Tuman darajasidagi kuzatuv yo‘q"
        description="Joriy snapshotda narx.stat.uz haftalik tuman narxlari yo‘q. Ular «Manbalar» bo‘limida yuklanib, snapshot qayta qurilgach, shu yerda ko‘rinadi."
      />
    )
  } else if (missingProduct) {
    body = (
      <>
        {head(
          <>
            <strong>{shortProduct}</strong> · –
          </>,
        )}
        <EmptyState
          icon="location"
          title="So‘ralgan mahsulot topilmadi"
          description={`${
            rejected.productKey
              ? `Havoladagi «${linkText(missingProduct)}» mahsulot kaliti emas.`
              : `Havoladagi «${linkText(missingProduct)}» mahsuloti «${dataset.label}» to‘plamida yo‘q.`
          } Uning o‘rniga boshqa mahsulot ko‘rsatilmadi: ro‘yxatdan mahsulot tanlang.`}
          action={
            <Button size="sm" variant="secondary" onPress={() => update({ productKey: null })}>
              Asosiy mahsulotni ko‘rsatish
            </Button>
          }
        />
      </>
    )
  } else if (nothingToShow || !productKey) {
    body = (
      <>
        {head(<strong>{shortProduct}</strong>)}
        {nothingToShow ? (
          <EmptyState icon="location" title="Bu to‘plamda mahsulot yo‘q" description="Kuzatuvlar so‘ralmadi." />
        ) : (
          <Skeleton shape="block" height="28rem" />
        )}
      </>
    )
  } else if (view.region) {
    const region = view.region
    body = (
      <RegionLevel
        dataset={dataset}
        productKey={productKey}
        shortProduct={shortProduct}
        region={region}
        district={view.district}
        requestedPeriod={selection.period}
        rejectedPeriod={rejected.period}
        placeLines={lines}
        head={head}
        onSelectDistrict={(soato) => update({ region: region.soato, soato })}
        onSelectPeriod={(period) => update({ period })}
      />
    )
  } else {
    body = (
      <RepublicLevel
        dataset={dataset}
        productKey={productKey}
        shortProduct={shortProduct}
        requestedPeriod={selection.period}
        rejectedPeriod={rejected.period}
        placeLines={lines}
        head={head}
        onSelectRegion={(soato) => update({ region: soato, soato: null }, { push: true })}
      />
    )
  }

  return (
    <div className={styles.page}>
      {header}
      {syntheticNotice}
      <section ref={levelRef} tabIndex={-1} aria-label={view.region?.statName ?? 'O‘zbekiston'} className={styles.level}>
        {body}
      </section>
    </div>
  )
}
