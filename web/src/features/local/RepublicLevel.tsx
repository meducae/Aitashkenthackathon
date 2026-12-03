/**
 * The republic level of /hududlar (NARX-NAZORATI §12): the stat agency's own region rows of one week on the map of the
 * 14 regions, ranked beside it; choosing a region opens its districts. Values: `GET /observations/regions`. A product
 * the source publishes by district only (narx.stat.uz fuels: 422 `unknown_series`) leaves the map a region chooser.
 */
import { useMemo, type ReactNode } from 'react'
import { ApiProblem, problemMessage } from '../../api/client'
import type { ObservationDatasetOut } from '../../api/generated/contracts'
import { ErrorState, Skeleton } from '../../design-system/components'
import { formatPercent } from '../../lib/format'
import { ResultLimitations } from '../shared/ResultLimitations'
import { regionPriceType, useRegionObservations } from './api'
import { decimalToNumber } from './decimal'
import { formatDayUz, formatPrice, formatWeekUz, linkText } from './format'
import { displayValue, publishedBasis, type RegionObservation } from './model'
import { RegionMap, type RegionValue } from './RegionMap'
import { LinkNotice } from './RegionLevel'
import styles from './Local.module.css'

export interface RepublicLevelProps {
  dataset: ObservationDatasetOut
  productKey: string
  shortProduct: string
  /** The link's period (first day), and a `davr` that is no calendar day, verbatim. */
  requestedPeriod: string | null
  rejectedPeriod: string | null
  placeLines: readonly string[]
  head: (headline: ReactNode) => ReactNode
  onSelectRegion: (soato: string) => void
}

/** The week's name: the source's own day when every region row agrees on one, else the week itself. */
function weekName(rows: readonly RegionObservation[], period: string | null): string {
  const days = new Set(rows.map((r) => r.sourceDay))
  const [only] = days
  return days.size === 1 && only ? formatDayUz(only) : formatWeekUz(period)
}

export function RepublicLevel({ dataset, productKey, shortProduct, requestedPeriod, rejectedPeriod, placeLines, head, onSelectRegion }: RepublicLevelProps) {
  const priceType = regionPriceType(dataset)
  const requested = useRegionObservations(dataset.dataset_id, productKey, priceType, requestedPeriod)
  // A week the link names that has no region rows: the newest week instead, said so.
  const emptyWeek = Boolean(requestedPeriod && requested.data && requested.data.rows.length === 0)
  const newest = useRegionObservations(dataset.dataset_id, productKey, emptyWeek ? priceType : null, null)
  const shown = emptyWeek ? newest : requested
  const districtOnly = !priceType || (requested.error instanceof ApiProblem && requested.error.code === 'unknown_series')

  const rows = useMemo(() => shown.data?.rows ?? [], [shown.data])
  const published = useMemo(() => publishedBasis(rows), [rows])
  const values = useMemo(() => {
    const out = new Map<string, RegionValue>()
    for (const row of rows) {
      const value = displayValue(row, published)
      // The percent and its arrow come from one field (the service's change_pct), never from two bases.
      const pct = row.changePct
      const direction: RegionValue['direction'] = pct === null ? undefined : pct > 0 ? 'up' : pct < 0 ? 'down' : 'flat'
      out.set(row.soato, {
        value: decimalToNumber(value.value),
        text: formatPrice(value.value),
        ...(pct !== null ? { changeText: formatPercent(pct, 2), direction } : {}),
      })
    }
    return out
  }, [rows, published])
  const unit = rows.length ? displayValue(rows[0], published).unit : null
  const week = shown.data ? weekName(rows, shown.data.period) : null

  const lines = [
    ...(rejectedPeriod && week ? [`Havoladagi «${linkText(rejectedPeriod)}» sana emas: ${week} ko‘rsatilmoqda.`] : []),
    ...(emptyWeek && requestedPeriod && week ? [`${formatWeekUz(requestedPeriod)}da bu mahsulotning hudud qatorlari yo‘q: ${week} ko‘rsatilmoqda.`] : []),
    ...placeLines,
  ]
  // The same, in a state that shows no week (chooser, error): what the link asked for is still said.
  const linkLines = [...(rejectedPeriod ? [`Havoladagi «${linkText(rejectedPeriod)}» sana emas.`] : []), ...placeLines]

  let body: ReactNode
  if (districtOnly) {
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
        <RegionMap
          values={values}
          title={`${shortProduct} · ${week ?? ''}`}
          legend={{ label: 'Narx', unit: unit ?? undefined }}
          onSelect={onSelectRegion}
          dataClass={dataset.data_class}
          tableLayout="side"
          selectWithoutValue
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
