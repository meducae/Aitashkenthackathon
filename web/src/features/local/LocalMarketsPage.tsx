/**
 * Mahalliy bozorlar (/hududlar), directive 06 «Narx nazorati» and directive 09 §11: where, which product, which price,
 * how much it changed between which two observed dates, and which source line proves it, from the republic down to a
 * district (NARX-NAZORATI §12). The selection is the terminal state (decision 62: `product_key`, `region`, `district`,
 * `frame`, `origin`, `dataset_id`); the level follows from it (levels.ts). Data: observed datasets of the current
 * snapshot only.
 */
import { useEffect, useMemo, useRef, type ReactNode } from 'react'
import { problemMessage } from '../../api/client'
import { Breadcrumbs, Button, EmptyState, ErrorState, Link, Notice, PageHeader, Select, Skeleton } from '../../design-system/components'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { DATA_CLASS_LABELS_UZ } from '../shared/dataClass'
import { AsOf, StaleNotice } from '../shared/AsOf'
import { freshnessOf, useFreshness } from '../shared/sourcesApi'
import { DemoPath } from './DemoPath'
import { DEFAULT_PRODUCT_ID, mapDataset, useAllDatasets, useDistrictObservations, useProductDatasets, useRegionObservations, useRegionPriceType } from './api'
import { terminalHref, useTerminalState } from '../../workspace/terminal'
import { linkText } from './format'
import { placeLines, resolveLevel } from './levels'
import { latestDay } from './model'
import { RegionLevel } from './RegionLevel'
import { RepublicLevel } from './RepublicLevel'
import { DEFAULT_LAYER, layerById } from './spatial/layers/registry'
import styles from './Local.module.css'

/** What a data origin other than observed means here: this page shows observed prices only and never mixes them. */
const ORIGIN_NOTICES = {
  synthetic: {
    title: `${DATA_CLASS_LABELS_UZ.synthetic_evaluation} rejimi`,
    text: 'Sintetik do‘konlar va ularning narxlari bu sahifada yo‘q: bu yerda faqat kuzatilgan narxlar ko‘rsatiladi va ular sintetik ma’lumot bilan aralashtirilmaydi.',
  },
  simulated: {
    title: `${DATA_CLASS_LABELS_UZ.simulation_output} rejimi`,
    text: 'Simulyatsiya natijalari bu sahifada yo‘q: bu yerda faqat kuzatilgan narxlar ko‘rsatiladi va ular simulyatsiya bilan aralashtirilmaydi.',
  },
} as const

export default function LocalMarketsPage() {
  const [state, update] = useTerminalState()

  useEffect(() => {
    document.title = 'Mahalliy bozorlar'
  }, [])

  const all = useAllDatasets()
  const dataset = mapDataset(all.data) ?? undefined
  // A data source chosen in another view that has no district observations: said so, never swapped for this one.
  const otherDataset = state.dataset_id && dataset && state.dataset_id !== dataset.dataset_id ? state.dataset_id : null
  const defaults = useProductDatasets(DEFAULT_PRODUCT_ID)
  const defaultKey = defaults.data?.find((d) => d.dataset_id === dataset?.dataset_id)?.product_keys[0]?.product_key ?? null
  // A product named in the link that this dataset does not have is said so, never replaced by another product.
  const missingProduct =
    state.product_key && dataset && !dataset.product_keys.some((k) => k.product_key === state.product_key) ? state.product_key : null
  const productKey =
    otherDataset || missingProduct
      ? null
      : (state.product_key ?? defaultKey ?? (defaults.isPending ? null : (dataset?.product_keys[0]?.product_key ?? null)))
  const product = dataset?.product_keys.find((k) => k.product_key === productKey)
  // The dataset lists no product: nothing to ask for (the query stays disabled, so say so).
  const nothingToShow = Boolean(dataset) && !otherDataset && !missingProduct && !defaults.isPending && !productKey

  const view = useMemo(() => resolveLevel({ region: state.region, district: state.district }), [state.region, state.district])
  const lines = useMemo(() => placeLines(view), [view])
  // The district map shows the price only (the registry's layers are region layers): a `layer` it cannot show is said.
  const districtLayer = state.layer && state.layer !== DEFAULT_LAYER.id ? (layerById(state.layer)?.title ?? linkText(state.layer)) : null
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
  const { priceType: regionType } = useRegionPriceType(dataset, productKey)
  const newestRegions = useRegionObservations(dataset?.dataset_id ?? null, productKey, view.region ? null : regionType, null)
  const asOf = view.region
    ? latestDay((districtRows.data?.rows ?? []).map((r) => ({ period: r.period, day: r.sourceDate })))
    : latestDay((newestRegions.data?.rows ?? []).map((r) => ({ period: newestRegions.data?.period ?? '', day: r.sourceDay })))
  const productLabel = product?.spec_label ?? product?.label ?? 'Mahsulot'
  const shortProduct = product?.label.split(' · ')[0] ?? productLabel

  // Links up a level keep the product, the frame and the rest of the terminal state.
  const crumbs = view.region
    ? [
        { label: 'O‘zbekiston', href: terminalHref('/hududlar', state, { region: null, district: null }) },
        view.district
          ? { label: view.region.statName, href: terminalHref('/hududlar', state, { region: view.region.soato, district: null }) }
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

  const origin = state.origin === 'synthetic' || state.origin === 'simulated' ? ORIGIN_NOTICES[state.origin] : null
  const originNotice = origin ? (
    <Notice tone="warning" live="off" title={origin.title}>
      {origin.text}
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
            onSelectionChange={(key) => update({ product_key: String(key) })}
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
    // No district rows in the snapshot: say so, point to where they are loaded, and keep the demo's next steps one
    // action away (the store decision histories and the simulator do not depend on district rows).
    body = (
      <>
        <EmptyState
          icon="location"
          title="Tuman darajasidagi kuzatuv yo‘q"
          description="Joriy snapshotda narx.stat.uz haftalik tuman narxlari yo‘q. Ular «Manbalar» bo‘limida yuklanib, snapshot qayta qurilgach, shu yerda ko‘rinadi."
          action={
            <Link href="/manbalar" variant="standalone">
              Manbalar
            </Link>
          }
        />
        <DemoPath productKey={null} productLabel="" />
      </>
    )
  } else if (otherDataset) {
    body = (
      <EmptyState
        icon="location"
        title="Tanlangan manbada tuman narxlari yo‘q"
        description={`Havoladagi «${linkText(otherDataset)}» manbasi bu sahifada ko‘rsatilmaydi: tuman narxlari faqat «${dataset.label}» to‘plamida bor. Uning o‘rniga boshqa manba ko‘rsatilmadi.`}
        action={
          <Button size="sm" variant="secondary" onPress={() => update({ dataset_id: null })}>
            Tuman narxlarini ko‘rsatish
          </Button>
        }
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
          description={`Havoladagi «${linkText(missingProduct)}» mahsuloti «${dataset.label}» to‘plamida yo‘q. Uning o‘rniga boshqa mahsulot ko‘rsatilmadi: ro‘yxatdan mahsulot tanlang.`}
          action={
            <Button size="sm" variant="secondary" onPress={() => update({ product_key: null })}>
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
        requestedPeriod={state.frame}
        placeLines={districtLayer ? [...lines, `«${districtLayer}» ko‘rsatkichi tumanlar xaritasida yo‘q: narx ko‘rsatilmoqda.`] : lines}
        head={head}
        // A district is a selection (a history entry); a week on the date strip is scrubbing (it replaces the entry).
        onSelectDistrict={(soato) => update({ district: soato })}
        onSelectPeriod={(period) => update({ frame: period })}
      />
    )
  } else {
    body = (
      <RepublicLevel
        dataset={dataset}
        productKey={productKey}
        shortProduct={shortProduct}
        requestedPeriod={state.frame}
        placeLines={lines}
        head={head}
        onSelectRegion={(soato) => update({ region: soato, district: null })}
      />
    )
  }

  return (
    <div className={styles.page}>
      {header}
      {originNotice}
      <section ref={levelRef} tabIndex={-1} aria-label={view.region?.statName ?? 'O‘zbekiston'} className={styles.level}>
        {body}
      </section>
    </div>
  )
}
