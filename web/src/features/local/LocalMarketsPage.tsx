/**
 * Mahalliy bozorlar (/hududlar), directive 06 «Narx nazorati»: where, which product, which price, how much it changed
 * between which two observed dates, and which source line proves it. Map, date strip, table, chart and evidence sheet
 * read one selection (selection.ts). Data: observed district datasets of the current snapshot only.
 */
import { useEffect, useMemo, type ReactNode } from 'react'
import { problemMessage } from '../../api/client'
import { Button, EmptyState, ErrorState, Notice, PageHeader, Select, Skeleton } from '../../design-system/components'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { DATA_CLASS_LABELS_UZ } from '../shared/dataClass'
import { AsOf, StaleNotice } from '../shared/AsOf'
import { ResultLimitations } from '../shared/ResultLimitations'
import { freshnessOf, useFreshness } from '../shared/sourcesApi'
import { DEFAULT_PRODUCT_ID, mapDataset, useAllDatasets, useDistrictObservations, useProductDatasets } from './api'
import { CityContext } from './CityContext'
import { DateStrip } from './DateStrip'
import { decimalToNumber } from './decimal'
import type { MapDistrict } from './DistrictMap'
import { TASHKENT_DISTRICTS, districtBySoato } from './districts'
import { DistrictTable } from './DistrictTable'
import { EvidenceSheet } from './EvidenceSheet'
import { changeSpoken, DIRECTION_MARK, formatChange, formatDayUz, formatPrice, linkText } from './format'
import { MapArea } from './MapArea'
import { displayChange, displayValue, levelClasses, observationsAt, periodsOf, publishedBasis, seriesOf, unmatchedRows } from './model'
import { resolvePeriod, useLocalSelection } from './selection'
import styles from './Local.module.css'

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

  const observations = useDistrictObservations(dataset?.dataset_id ?? null, productKey)
  const rows = useMemo(() => observations.data?.rows ?? [], [observations.data])
  const periods = useMemo(() => periodsOf(rows), [rows])
  const period = resolvePeriod(selection.period, periods)
  const at = useMemo(() => observationsAt(rows, period), [rows, period])
  // One unit for everything compared in this period (map fill, legend, table).
  const published = useMemo(() => publishedBasis([...at.values()].map((e) => e.row)), [at])
  const selectedKey = districtBySoato(selection.soato)
  const selectedRow = selectedKey ? (at.get(selectedKey.soato)?.row ?? null) : null
  const series = useMemo(() => seriesOf(rows, selection.soato), [rows, selection.soato])
  const outside = useMemo(() => unmatchedRows(rows).filter((r) => r.period === period), [rows, period])

  const sourceDates = useMemo(() => {
    const out = new Map<string, string>()
    for (const p of periods) {
      const days = new Set(rows.filter((r) => r.period === p).map((r) => r.sourceDate))
      const [only] = days
      if (days.size === 1 && only) out.set(p, only)
    }
    return out
  }, [rows, periods])
  const shownDay = period ? (sourceDates.get(period) ?? period) : null

  const mapDistricts = useMemo<MapDistrict[]>(() => {
    const values = new Map<string, number>()
    for (const [soato, { row }] of at) values.set(soato, decimalToNumber(displayValue(row, published).value))
    const { classes } = levelClasses(values)
    return TASHKENT_DISTRICTS.map((key) => {
      const entry = at.get(key.soato)
      if (!entry) {
        return { soato: key.soato, relation: key.osmRelation, label: key.label, observed: false, valueText: null, changeMark: null, changeText: null, direction: null, level: null, spoken: `${key.label}: bu davrda kuzatuv yo‘q` }
      }
      const value = displayValue(entry.row, published)
      const change = displayChange(entry.row, published)
      return {
        soato: key.soato,
        relation: key.osmRelation,
        label: key.label,
        observed: true,
        valueText: formatPrice(value.value),
        changeMark: change ? DIRECTION_MARK[change.direction] : null,
        changeText: change ? formatChange(change.value) : null,
        direction: change?.direction ?? null,
        level: classes.get(key.soato) ?? null,
        spoken: `${key.label}: ${formatPrice(value.value)} ${value.unit}${change ? `, ${changeSpoken(change)}` : ''}`,
      }
    })
  }, [at, published])

  const range = useMemo(() => {
    const entries = [...at.values()].map((e) => displayValue(e.row, published))
    if (entries.length === 0) return null
    const sorted = [...entries].sort((a, b) => decimalToNumber(a.value) - decimalToNumber(b.value))
    return { min: sorted[0].value, max: sorted.at(-1)!.value, unit: sorted[0].unit }
  }, [at, published])

  const freshness = freshnessOf(useFreshness().data, dataset?.dataset_id)
  const latestDay = periods.length ? (sourceDates.get(periods.at(-1)!) ?? periods.at(-1)!) : null

  const select = (soato: string) => update({ soato })
  // A week or district named in the link that is malformed or does not exist here: the page says what it shows instead.
  const notADay = rejected.period
  const missingPeriod = selection.period && periods.length > 0 && !periods.includes(selection.period) ? selection.period : null
  const missingDistrict = rejected.soato ?? (selection.soato && !selectedKey ? selection.soato : null)
  const productLabel = product?.spec_label ?? product?.label ?? 'Mahsulot'
  const shortProduct = product?.label.split(' · ')[0] ?? productLabel

  const header = (
    <PageHeader
      title="Mahalliy bozorlar"
      description="Toshkent tumanlaridagi chakana narxlar: qayerda, qaysi mahsulot, qaysi ikki kuzatuv orasida qancha o‘zgargan va bu qaysi manba satridan olingan."
      meta={
        dataset ? (
          <span className={styles.headerMeta}>
            <DataClassBadge value={dataset.data_class} size="sm" />
            <span>{dataset.label}</span>
            {latestDay ? <AsOf date={latestDay} freshness={freshness} /> : null}
            <SourceLink url={dataset.source_url} />
          </span>
        ) : null
      }
    />
  )

  const syntheticNotice = selection.synthetic ? (
    <Notice tone="warning" live="off" title={`${DATA_CLASS_LABELS_UZ.synthetic_evaluation} rejimi`}>
      Sintetik do‘konlar va ularning narxlari bu sahifada yo‘q: bu yerda faqat kuzatilgan tuman narxlari ko‘rsatiladi va ular sintetik
      ma’lumot bilan aralashtirilmaydi.
    </Notice>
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
  } else {
    body = (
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
            <strong>{shortProduct}</strong> · {shownDay ? formatDayUz(shownDay) : '–'}
          </p>
        </div>

        <NonObservedNotice value={dataset.data_class} datasetLabel={dataset.label} />
        <StaleNotice freshness={freshness} label={dataset.label} />

        {missingProduct ? (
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
        ) : nothingToShow ? (
          <EmptyState icon="location" title="Bu to‘plamda mahsulot yo‘q" description="Tuman kuzatuvlari so‘ralmadi." />
        ) : observations.isPending ? (
          <Skeleton shape="block" height="28rem" />
        ) : observations.isError ? (
          <ErrorState
            title="Tuman kuzatuvlari yuklanmadi"
            description={problemMessage(observations.error)}
            onRetry={() => observations.refetch()}
            isRetrying={observations.isFetching}
          />
        ) : periods.length === 0 ? (
          <EmptyState icon="location" title="Bu mahsulot tumanlarda kuzatilmagan" description="Boshqa mahsulotni tanlang." />
        ) : (
          <>
            {notADay || missingPeriod || missingDistrict ? (
              <Notice tone="info" live="off" title="Havoladagi tanlov topilmadi">
                {notADay ? (
                  <span className={styles.noticeLine}>
                    Havoladagi «{linkText(notADay)}» sana emas: {shownDay ? formatDayUz(shownDay) : 'oxirgi'} kuzatuvi ko‘rsatilmoqda.
                  </span>
                ) : null}
                {missingPeriod ? (
                  <span className={styles.noticeLine}>
                    {formatDayUz(missingPeriod)} haftasida bu mahsulot kuzatilmagan: {shownDay ? formatDayUz(shownDay) : 'oxirgi'} kuzatuvi
                    ko‘rsatilmoqda.
                  </span>
                ) : null}
                {missingDistrict ? (
                  <span className={styles.noticeLine}>«{linkText(missingDistrict)}» kodi Toshkent tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.</span>
                ) : null}
              </Notice>
            ) : null}
            <div className={styles.workspace}>
              <div className={styles.mapColumn}>
                <MapArea districts={mapDistricts} selected={selection.soato} onSelect={select} range={range} />
                <DateStrip periods={periods} sourceDates={sourceDates} selected={period} freq={dataset.freq} onSelect={(p) => update({ period: p })} />
              </div>
              <aside className={styles.sheetColumn} aria-label="Dalil varag‘i">
                <EvidenceSheet
                  datasetId={dataset.dataset_id}
                  datasetLabel={dataset.label}
                  dataClass={dataset.data_class}
                  productLabel={shortProduct}
                  productKey={productKey}
                  district={selectedKey}
                  row={selectedRow}
                  series={series}
                  period={period}
                  sourceUrl={dataset.source_url}
                />
              </aside>
            </div>

            <DistrictTable
              caption={`Tumanlar · ${shortProduct} · ${shownDay ? formatDayUz(shownDay) : ''}`}
              observations={at}
              published={published}
              selected={selection.soato}
              onSelect={select}
            />
            {outside.length > 0 ? (
              <p className={styles.caption}>
                Toshkent tumanlari kalit jadvaliga mos kelmagan {outside.length} ta qator xaritada ko‘rsatilmadi (boshqa hudud yoki SOATO kodisiz nom).
              </p>
            ) : null}

            <CityContext productKey={productKey} districtPeriod={period} districtDay={shownDay} districtFreq={dataset.freq} />
            <ResultLimitations result={observations.data?.result} />
          </>
        )}
      </>
    )
  }

  return (
    <div className={styles.page}>
      {header}
      {syntheticNotice}
      {body}
    </div>
  )
}
