/**
 * The region level of /hududlar (NARX-NAZORATI §12): the region's districts on the map, the date strip, the evidence
 * sheet of the selected district, the dated table with the region's own row as the benchmark, and the limitations.
 * Values: `GET /geographic-markets/observations` for the region; the benchmark: the stat agency's region row from
 * `GET /observations/regions` for the same period, shown only on the districts' basis.
 */
import { useMemo, type ReactNode } from 'react'
import { ApiProblem, problemMessage } from '../../api/client'
import type { ObservationDatasetOut } from '../../api/generated/contracts'
import { EmptyState, ErrorState, Notice, Skeleton } from '../../design-system/components'
import { ResultLimitations } from '../shared/ResultLimitations'
import { useDistrictObservations, useRegionObservations, useRegionPriceType } from './api'
import { CityContext } from './CityContext'
import { DateStrip } from './DateStrip'
import { DemoPath } from './DemoPath'
import { decimalToNumber } from './decimal'
import { districtFile, districtsOf, type DistrictKey } from './districtIndex'
import type { MapDistrict } from './DistrictMap'
import { DistrictTable, type TableBenchmark } from './DistrictTable'
import { EvidenceSheet } from './EvidenceSheet'
import { changeSpoken, DIRECTION_MARK, formatChange, formatDayUz, formatPrice } from './format'
import { MapArea } from './MapArea'
import {
  benchmarkOf,
  displayChange,
  displayValue,
  levelClasses,
  observationsAt,
  periodsOf,
  publishedBasis,
  seriesOf,
  unmatchedRows,
} from './model'
import type { RegionKey } from './regions'
import { resolvePeriod } from './selection'
import styles from './Local.module.css'

/** Toshkent shahri: the only region with SIAT's monthly city context. */
const TASHKENT_CITY = '1726'

export interface RegionLevelProps {
  dataset: ObservationDatasetOut
  productKey: string
  shortProduct: string
  region: RegionKey
  district: DistrictKey | null
  /** The terminal state's frame: the period (its first day) the link asks for; null: the newest. */
  requestedPeriod: string | null
  /** Lines about the link's region or district that could not be shown (`placeLines`). */
  placeLines: readonly string[]
  /** The toolbar (product picker and this headline) and the dataset's notices. */
  head: (headline: ReactNode) => ReactNode
  onSelectDistrict: (soato: string) => void
  onSelectPeriod: (period: string) => void
}

export function RegionLevel({
  dataset,
  productKey,
  shortProduct,
  region,
  district,
  requestedPeriod,
  placeLines,
  head,
  onSelectDistrict,
  onSelectPeriod,
}: RegionLevelProps) {
  const observations = useDistrictObservations(dataset.dataset_id, productKey, region.regionId)
  const rows = useMemo(() => observations.data?.rows ?? [], [observations.data])
  const periods = useMemo(() => periodsOf(rows), [rows])
  const period = resolvePeriod(requestedPeriod, periods)
  const at = useMemo(() => observationsAt(rows, period, region.soato), [rows, period, region.soato])
  // One unit for everything compared in this period (map fill, legend, table, benchmark).
  const atRows = useMemo(() => [...at.values()].map((e) => e.row), [at])
  const published = useMemo(() => publishedBasis(atRows), [atRows])
  const selectedRow = district ? (at.get(district.soato)?.row ?? null) : null
  const series = useMemo(() => seriesOf(rows, district?.soato ?? null, region.soato), [rows, district, region.soato])
  const outside = useMemo(() => unmatchedRows(rows, region.soato).filter((r) => r.period === period), [rows, region.soato, period])
  const districts = districtsOf(region.soato)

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

  // The stat agency's own row of the region for the same period (no request before the period is known).
  const { priceType: regionType } = useRegionPriceType(dataset, productKey)
  const regionValues = useRegionObservations(dataset.dataset_id, productKey, period ? regionType : null, period)
  const benchmark = useMemo<TableBenchmark | null>(() => {
    const own = regionValues.data?.rows.find((r) => r.soato === region.soato)
    const shown = benchmarkOf(own, atRows, published)
    if (!own || !shown) return null
    const previousDay = own.previousSourceDay ?? (own.sourceDay ? null : (regionValues.data?.previousPeriod ?? null))
    return { label: region.statName, ...shown, previousDay }
  }, [regionValues.data, region, atRows, published])
  // No region row for this product (422 `unknown_series`, district-only fuels) is an answer; any other failure is said.
  const benchmarkFailed =
    regionValues.isError && !(regionValues.error instanceof ApiProblem && regionValues.error.code === 'unknown_series')

  const mapDistricts = useMemo<MapDistrict[]>(() => {
    const values = new Map<string, number>()
    for (const [soato, { row }] of at) values.set(soato, decimalToNumber(displayValue(row, published).value))
    const { classes } = levelClasses(values)
    return districts.flatMap((key): MapDistrict[] => {
      if (key.osmRelation === null) return []
      const entry = at.get(key.soato)
      if (!entry) {
        return [{ soato: key.soato, relation: key.osmRelation, label: key.label, observed: false, valueText: null, changeMark: null, changeText: null, direction: null, level: null, spoken: `${key.label}: bu davrda kuzatuv yo‘q` }]
      }
      const value = displayValue(entry.row, published)
      const change = displayChange(entry.row, published)
      return [
        {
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
        },
      ]
    })
  }, [at, published, districts])
  const undrawn = districts.filter((d) => d.osmRelation === null)

  const range = useMemo(() => {
    const entries = atRows.map((row) => displayValue(row, published))
    if (entries.length === 0) return null
    const sorted = [...entries].sort((a, b) => decimalToNumber(a.value) - decimalToNumber(b.value))
    return { min: sorted[0].value, max: sorted.at(-1)!.value, unit: sorted[0].unit }
  }, [atRows, published])

  const missingPeriod = requestedPeriod && periods.length > 0 && !periods.includes(requestedPeriod) ? requestedPeriod : null
  const shown = shownDay ? formatDayUz(shownDay) : 'oxirgi'
  const lines = [
    ...(missingPeriod ? [`${formatDayUz(missingPeriod)} haftasida bu mahsulot ${region.statName} tumanlarida kuzatilmagan: ${shown} kuzatuvi ko‘rsatilmoqda.`] : []),
    ...placeLines,
  ]
  // In a state that shows no observation (error, none observed), what the link asked for is still said.
  const linkLines = placeLines

  let body: ReactNode
  if (observations.isPending) {
    body = <Skeleton shape="block" height="28rem" />
  } else if (observations.isError) {
    body = (
      <>
        {linkLines.length ? <LinkNotice lines={linkLines} /> : null}
        <ErrorState
          title="Tuman kuzatuvlari yuklanmadi"
          description={problemMessage(observations.error)}
          onRetry={() => observations.refetch()}
          isRetrying={observations.isFetching}
        />
      </>
    )
  } else if (periods.length === 0) {
    body = (
      <>
        {linkLines.length ? <LinkNotice lines={linkLines} /> : null}
        <EmptyState icon="location" title={`Bu mahsulot ${region.statName} tumanlarida kuzatilmagan`} description="Boshqa mahsulot yoki hududni tanlang." />
      </>
    )
  } else {
    body = (
      <>
        {lines.length ? <LinkNotice lines={lines} /> : null}
        <div className={styles.workspace}>
          <div className={styles.mapColumn}>
            <MapArea
              key={region.soato}
              file={districtFile(region.soato)!}
              title={`${region.statName} tumanlari xaritasi`}
              districts={mapDistricts}
              selected={district?.soato ?? null}
              onSelect={onSelectDistrict}
              range={range}
            />
            {undrawn.length ? (
              <p className={styles.caption}>{undrawn.map((d) => d.label).join(', ')}: OpenStreetMapda chegarasi yo‘q, qiymati jadvalda.</p>
            ) : null}
            <DateStrip periods={periods} sourceDates={sourceDates} selected={period} freq={dataset.freq} onSelect={onSelectPeriod} />
          </div>
          <aside className={styles.sheetColumn} aria-label="Dalil varag‘i">
            <EvidenceSheet
              datasetId={dataset.dataset_id}
              datasetLabel={dataset.label}
              dataClass={dataset.data_class}
              productLabel={shortProduct}
              productKey={productKey}
              regionId={region.regionId}
              district={district}
              row={selectedRow}
              series={series}
              period={period}
              sourceUrl={dataset.source_url}
              onSelectPeriod={onSelectPeriod}
            />
            <DemoPath productKey={productKey} productLabel={shortProduct} />
          </aside>
        </div>

        <DistrictTable
          caption={`${region.statName} tumanlari · ${shortProduct} · ${shownDay ? formatDayUz(shownDay) : ''}`}
          districts={districts}
          observations={at}
          benchmark={benchmark}
          published={published}
          selected={district?.soato ?? null}
          onSelect={onSelectDistrict}
        />
        {benchmarkFailed ? (
          <p className={styles.caption}>
            {region.statName} hudud qatori yuklanmadi: {problemMessage(regionValues.error)}
          </p>
        ) : null}
        {outside.length > 0 ? (
          <p className={styles.caption}>
            {region.statName} tumanlari ro‘yxatiga mos kelmagan {outside.length} ta qator xaritada ko‘rsatilmadi (boshqa hudud yoki SOATO kodisiz nom).
          </p>
        ) : null}

        {region.soato === TASHKENT_CITY ? (
          <CityContext productKey={productKey} districtPeriod={period} districtDay={shownDay} districtFreq={dataset.freq} />
        ) : null}
        <ResultLimitations result={observations.data?.result} />
      </>
    )
  }

  return (
    <>
      {head(
        <>
          {/* The measure and its unit come first: the district map shows price levels, not the republic's % change. */}
          <strong>{shortProduct}</strong> · narx darajasi{range?.unit ? `, ${range.unit}` : ''} · {shownDay ? formatDayUz(shownDay) : '–'}
        </>,
      )}
      {body}
    </>
  )
}

/** What the link asked for that is not shown, one line each (never a quiet swap). */
export function LinkNotice({ lines }: { lines: readonly string[] }) {
  return (
    <Notice tone="info" live="off" title="Havoladagi tanlov topilmadi">
      {lines.map((line) => (
        <span key={line} className={styles.noticeLine}>
          {line}
        </span>
      ))}
    </Notice>
  )
}
