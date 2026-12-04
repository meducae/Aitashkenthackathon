/**
 * The republic level of /hududlar (NARX-NAZORATI §12, §13.3): the stat agency's own region rows of one week on the map
 * of the 14 regions, ranked beside it, as the registry layer the terminal state names (`RegionLayerMap`: the price or
 * its change); choosing a region opens its districts. Values: `GET /observations/regions`. A product the source
 * publishes by district only (narx.stat.uz fuels: 422 `unknown_series`) leaves the map a region chooser.
 */
import { useMemo, type ReactNode } from 'react'
import { ApiProblem, problemMessage } from '../../api/client'
import type { ObservationDatasetOut } from '../../api/generated/contracts'
import { ErrorState, Skeleton } from '../../design-system/components'
import { ResultLimitations } from '../shared/ResultLimitations'
import { useRegionObservations, useRegionPriceType } from './api'
import { formatWeekUz } from './format'
import { RegionMap } from './RegionMap'
import { LinkNotice } from './RegionLevel'
import { weekName } from './spatial/layers/data'
import { RegionLayerMap } from './spatial/RegionLayerMap'
import styles from './Local.module.css'

export interface RepublicLevelProps {
  dataset: ObservationDatasetOut
  productKey: string
  shortProduct: string
  /** The terminal state's frame: the period (its first day) the link asks for; null: the newest. */
  requestedPeriod: string | null
  placeLines: readonly string[]
  head: (headline: ReactNode) => ReactNode
  onSelectRegion: (soato: string) => void
}

export function RepublicLevel({ dataset, productKey, shortProduct, requestedPeriod, placeLines, head, onSelectRegion }: RepublicLevelProps) {
  // From the product's own listing: a product published by district only is never asked for region rows.
  const { priceType, pending } = useRegionPriceType(dataset, productKey)
  const requested = useRegionObservations(dataset.dataset_id, productKey, priceType, requestedPeriod)
  // A week the link names that has no region rows: the newest week instead, said so.
  const emptyWeek = Boolean(requestedPeriod && requested.data && requested.data.rows.length === 0)
  const newest = useRegionObservations(dataset.dataset_id, productKey, emptyWeek ? priceType : null, null)
  const shown = emptyWeek ? newest : requested
  const districtOnly = !pending && (!priceType || (requested.error instanceof ApiProblem && requested.error.code === 'unknown_series'))

  const rows = useMemo(() => shown.data?.rows ?? [], [shown.data])
  const week = shown.data ? weekName(rows, shown.data.period) : null

  const lines = [
    ...(emptyWeek && requestedPeriod && week ? [`${formatWeekUz(requestedPeriod)}da bu mahsulotning hudud qatorlari yo‘q: ${week} ko‘rsatilmoqda.`] : []),
    ...placeLines,
  ]
  // In a state that shows no week (chooser, error), what the link asked for is still said.
  const linkLines = placeLines

  let body: ReactNode
  if (pending) {
    body = <Skeleton shape="block" height="28rem" />
  } else if (districtOnly) {
    body = (
      <>
        {linkLines.length ? <LinkNotice lines={linkLines} /> : null}
        <RegionMap
          values={new Map()}
          title={`${shortProduct} · hududni tanlang`}
          legend={{ label: 'Narx' }}
          onSelect={onSelectRegion}
          dataClass={dataset.data_class}
          tableLayout="side"
          selectWithoutValue
          missingLabel="faqat tuman darajasida"
        />
        <p className={styles.caption}>Manba bu mahsulotni hududlar bo‘yicha emas, faqat tumanlar bo‘yicha e’lon qiladi: hududni tanlang.</p>
      </>
    )
  } else if (shown.isPending) {
    body = <Skeleton shape="block" height="28rem" />
  } else if (shown.isError) {
    body = (
      <>
        {linkLines.length ? <LinkNotice lines={linkLines} /> : null}
        <ErrorState
          title="Hudud qatorlari yuklanmadi"
          description={problemMessage(shown.error)}
          onRetry={() => shown.refetch()}
          isRetrying={shown.isFetching}
        />
      </>
    )
  } else {
    body = (
      <>
        {lines.length ? <LinkNotice lines={lines} /> : null}
        {/* The layer's provider asks the query `shown` asked (the same key): no second request. It writes `region` and
            `layer` to the terminal state itself, as onSelectRegion does. */}
        <RegionLayerMap
          query={{ datasetId: dataset.dataset_id, productKey, productId: null, frame: emptyWeek ? null : requestedPeriod, priceType }}
          title={`${shortProduct} · ${week ?? ''}`}
          dataClass={dataset.data_class}
        />
        {shown.data && shown.data.unknownRegions > 0 ? (
          <p className={styles.caption}>{shown.data.unknownRegions} ta qatorning hudud kodi ro‘yxatda yo‘q: xaritada ko‘rsatilmadi.</p>
        ) : null}
        <ResultLimitations result={shown.data?.result} />
      </>
    )
  }

  return (
    <>
      {head(
        <>
          <strong>{shortProduct}</strong>
          {districtOnly ? null : <> · {week ?? '–'}</>}
        </>,
      )}
      {body}
    </>
  )
}
