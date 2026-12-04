/**
 * The evidence sheet of the selected district and period: the value, the change from the district's previous observed
 * period with how it was computed and rounded, the observed weeks as a chart, and the stored source rows behind both
 * values (file, line, sha256, the verbatim row). Lineage is read for the map dataset only (narxstat_weekly). When a
 * row has no observation id, the sheet says the source line is not available; it never shows one as available.
 */
import type { UseQueryResult } from '@tanstack/react-query'
import { useRef } from 'react'
import { Focusable } from 'react-aria-components'
import { problemMessage } from '../../api/client'
import { Chart } from '../../charts/Chart'
import { Notice, Skeleton, Tooltip } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { Swap } from '../../design-system/motionPrimitives'
import { formatDate } from '../../lib/format'
import { HypothesisEntry, type CaseScope } from '../hypotheses/entry'
import { Mezon, type MezonState } from '../mezon'
import { DataClassBadge, SourceLink } from '../shared/DataClassBadge'
import { isDataClass } from '../shared/dataClass'
import { useLineages, type LineageOut } from '../shared/sourcesApi'
import { decimalToNumber, decimalsEqual, subtractDecimal } from './decimal'
import type { DistrictKey } from './districtIndex'
import { DIRECTION_MARK, ROUNDING_RULE, changeSpoken, formatChange, exactText, formatDayMonthUz, formatDayUz, formatPrice } from './format'
import { displayChange, displayValue, labelledIndices, publishedBasis, weeksBetween, type DisplayChange, type DistrictObservation } from './model'
import styles from './Local.module.css'

export interface EvidenceSheetProps {
  datasetId: string
  datasetLabel: string
  dataClass: string
  productLabel: string
  /** The selected product key (the case scope of the hypotheses entry). */
  productKey: string | null
  /** The server's id of the district's region (the case scope's region and market). */
  regionId: string
  district: DistrictKey | null
  /** The district's row in the selected period (null: not observed then). */
  row: DistrictObservation | null
  /** The district's observed periods, oldest first. */
  series: readonly DistrictObservation[]
  period: string | null
  sourceUrl: string | null
  /** A chart point chose a week: the same as the date strip (the map, the strip, the marker and the evidence follow). */
  onSelectPeriod?: (period: string) => void
}

const BASIS_TEXT: Record<DisplayChange['basis'], string> = {
  published: 'manba qatorlaridan qayta hisoblangan',
  snapshot: 'snapshot birligida xizmat hisoblagan farq',
}

/** The field of a verbatim source row that holds `text` exactly (the published value), if any. */
function fieldWith(raw: LineageOut['raw'], text: string | null): [string, string] | null {
  if (!raw || !text) return null
  return Object.entries(raw).find(([, v]) => v === text) ?? null
}

function SourceRow({ title, lineage, published }: { title: string; lineage: LineageOut; published: string | null }) {
  const matched = fieldWith(lineage.raw, published)
  return (
    <div className={styles.sourceRow}>
      <h4 className={styles.sourceRowTitle}>{title}</h4>
      <dl className={styles.facts}>
        <dt>Fayl</dt>
        <dd className={styles.mono}>{lineage.file?.name ?? '–'}</dd>
        <dt>Satr</dt>
        <dd className={styles.mono}>{lineage.line}</dd>
        <dt>sha256</dt>
        <dd className={styles.mono} title={lineage.file?.sha256 ?? undefined}>
          {lineage.file?.sha256 ? `${lineage.file.sha256.slice(0, 16)}…` : '–'}
        </dd>
        {matched ? (
          <>
            <dt>Qiymat ustuni</dt>
            <dd>
              <span className={styles.mono}>{matched[0]}</span> = <span className={styles.mono}>{matched[1]}</span>
            </dd>
          </>
        ) : null}
      </dl>
      {lineage.raw ? (
        <details className={styles.raw}>
          <summary>Manbadagi satr (o‘zgartirilmagan)</summary>
          <table className={styles.rawTable}>
            <tbody>
              {Object.entries(lineage.raw).map(([k, v]) => (
                <tr key={k}>
                  <th scope="row" className={styles.mono}>
                    {k}
                  </th>
                  <td className={styles.mono}>{v}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ) : (
        <p className={styles.muted}>Satr matni bu manba uchun ko‘rsatilmaydi.</p>
      )}
    </div>
  )
}

/**
 * A difference as the sheet shows every difference: whole so‘m, half to even, through lib/format (formatChange), so the
 * card and the sheet cannot disagree; the rule is stated once on the sheet. The service's exact text is on hover and
 * keyboard focus. Stored values are not touched.
 */
function Rounded({ value, unit }: { value: string; unit: string }) {
  return (
    <Tooltip content={`Aniq: ${exactText(value)} ${unit}`}>
      <Focusable>
        <span className={styles.rounded} tabIndex={0}>
          {formatChange(value)}
        </span>
      </Focusable>
    </Tooltip>
  )
}

interface RowCheckProps {
  current: LineageOut
  previous: LineageOut
  row: DistrictObservation
  change: DisplayChange
}

/**
 * Ties the change to its two source rows: each raw row must hold the published text the service used, and the service's
 * change must equal the difference of those two texts. Shown as agreeing or not, never hidden; the client adds no
 * figure of its own.
 */
function RowCheck({ current, previous, row, change }: RowCheckProps) {
  if (change.basis !== 'published' || !row.publishedValue || !row.previousPublishedValue) return null
  const a = fieldWith(current.raw, row.publishedValue)
  const b = fieldWith(previous.raw, row.previousPublishedValue)
  const difference = a && b ? subtractDecimal(a[1], b[1]) : null
  const agrees = difference !== null && decimalsEqual(difference, change.value)
  return (
    <p className={styles.recompute} data-agrees={agrees}>
      {agrees ? (
        <>
          <Icon name="check-circle" size={16} /> Farq shu ikki manba satridan olingan: {current.line}-satr{' '}
          <span className={styles.mono}>{a![1]}</span> − {previous.line}-satr <span className={styles.mono}>{b![1]}</span> ={' '}
          <Rounded value={change.value} unit={change.unit} /> {change.unit}.
        </>
      ) : (
        <>
          <Icon name="warning" size={16} /> Manba satrlari xizmat farqiga mos kelmadi: {current.line}-satrda{' '}
          <span className={styles.mono}>{a?.[1] ?? row.publishedValue + ' topilmadi'}</span>, {previous.line}-satrda{' '}
          <span className={styles.mono}>{b?.[1] ?? row.previousPublishedValue + ' topilmadi'}</span>; xizmat farqi{' '}
          <Rounded value={change.value} unit={change.unit} /> {change.unit}.
        </>
      )}
    </p>
  )
}

const DAY_MS = 86_400_000

/**
 * The district's observed weeks: one point per observation on a time axis, labelled at those days only. The line is
 * broken where weeks are missing and nothing is animated, so no unobserved day is drawn or tweened as a price.
 */
interface SeriesChartProps {
  series: readonly DistrictObservation[]
  /** One basis for the whole series, so every point shares the axis unit. */
  published: boolean
  period: string | null
  unit: string
  label: string
  /** A point chose its week (the date strip's handler): the map, the strip, the marker and the evidence follow. */
  onSelectPeriod?: (period: string) => void
}

function SeriesChart({ series, published, period, unit, label, onSelectPeriod }: SeriesChartProps) {
  const points = series.map((r) => {
    const day = r.sourceDate ?? r.period
    return { day, time: Date.parse(`${day}T00:00:00Z`), period: r.period, value: displayValue(r, published).value }
  })
  const times = points.map((p) => p.time)
  const labelTimes = labelledIndices(points.length, points.findIndex((p) => p.period === period)).map((i) => times[i])
  const data: unknown[] = []
  points.forEach((p, i) => {
    const prev = series[i - 1]
    if (prev && weeksBetween(prev.period, series[i].period) > 1) data.push({ value: [(points[i - 1].time + p.time) / 2, '-'] })
    const selected = p.period === period
    data.push({
      period: p.period,
      value: [p.time, decimalToNumber(p.value)],
      symbolSize: selected ? 12 : 7,
      label: selected ? { show: true, position: 'top', formatter: () => formatPrice(p.value) } : undefined,
      tooltip: { formatter: () => `${formatDayUz(p.day)}: ${formatPrice(p.value)} ${unit}` },
    })
  })
  // The chosen week's marker: a dashed line at its day, besides the larger, labelled point.
  const selectedTime = points.find((p) => p.period === period)?.time ?? null
  return (
    <Chart
      height={200}
      events={
        onSelectPeriod
          ? {
              click: (params) => {
                const picked = (params as { data?: { period?: string } }).data?.period
                if (picked) onSelectPeriod(picked)
              },
            }
          : undefined
      }
      ariaLabel={`${label}: ${points.map((p) => `${formatDayMonthUz(p.day)} ${formatPrice(p.value)}`).join(', ')} ${unit}`}
      deps={[points.map((p) => `${p.day}:${p.value}`).join('|'), period, unit]}
      notMerge
      build={(theme, base) => ({
        ...base,
        animation: false,
        grid: { left: 8, right: 48, top: 28, bottom: 8, containLabel: true },
        xAxis: {
          type: 'time',
          min: Math.min(...times) - 2 * DAY_MS,
          max: Math.max(...times) + 2 * DAY_MS,
          axisLabel: {
            color: theme.textMuted,
            // A tick at every observed week; dates for the selected week and every k-th week from it. hideOverlap only
            // guards a very narrow frame.
            customValues: labelTimes,
            hideOverlap: true,
            formatter: (v: number) => formatDayMonthUz(new Date(v).toISOString().slice(0, 10)),
          },
          axisTick: { customValues: times },
          axisLine: { lineStyle: { color: theme.axis } },
          splitLine: { show: false },
        },
        yAxis: {
          type: 'value',
          scale: true,
          name: unit,
          nameTextStyle: { color: theme.textMuted },
          axisLabel: { color: theme.textMuted, formatter: (v: number) => formatPrice(String(Math.round(v))) },
          splitLine: { lineStyle: { color: theme.grid } },
        },
        tooltip: { ...((base as { tooltip?: object }).tooltip ?? {}), trigger: 'item' },
        series: [
          {
            id: 'district',
            type: 'line',
            name: label,
            color: theme.roles.primary,
            showSymbol: true,
            symbolSize: 7,
            connectNulls: false,
            cursor: onSelectPeriod ? 'pointer' : 'default',
            label: { color: theme.text },
            markLine:
              selectedTime === null
                ? undefined
                : {
                    silent: true,
                    symbol: 'none',
                    animation: false,
                    label: { show: false },
                    lineStyle: { color: theme.roles.primary, type: 'dashed', width: 1 },
                    data: [{ xAxis: selectedTime }],
                  },
            data,
          },
        ],
      })}
    />
  )
}

/**
 * The scope of a case opened from this sheet (README decision 16): one dataset, one district, the two observed periods
 * behind the shown change. The district is the stat agency's aggregate (`narxstat:<SOATO>`) over the area
 * `district:<region>:<SOATO>` (hypotheses/marketId.ts), and is also named in the title and summary.
 */
function caseScope({
  datasetId,
  datasetLabel,
  dataClass,
  productLabel,
  productKey,
  regionId,
  district,
  row,
  change,
}: {
  datasetId: string
  datasetLabel: string
  dataClass: string
  productLabel: string
  productKey: string | null
  regionId: string
  district: DistrictKey
  row: DistrictObservation
  change: DisplayChange
}): CaseScope {
  const previous = change.basis === 'published' ? row.previousPublishedValue : row.previousValue
  const current = change.basis === 'published' ? row.publishedValue : row.value
  const from = formatDayUz(row.previousSourceDate ?? row.previousPeriod)
  const to = formatDayUz(row.sourceDate ?? row.period)
  const values = previous && current ? `${formatPrice(previous)} → ${formatPrice(current)} ${change.unit}, ` : ''
  return {
    title: `${district.label} · ${productLabel}: mahalliy narx`,
    summary:
      `${row.district ?? district.label}, ${productLabel}: ${values}${from} → ${to}; ` +
      `farq ${formatChange(change.value)} ${change.unit} (aniq ${exactText(change.value)}). Manba: ${datasetLabel}.`,
    dataset_id: datasetId,
    product_key: productKey,
    region_id: regionId,
    entity_ids: [`narxstat:${district.soato}`],
    market_id: `district:${regionId}:${district.soato}`,
    period_start: row.previousPeriod,
    period_end: row.period,
    data_class: isDataClass(dataClass) ? dataClass : null,
  }
}

export function EvidenceSheet({
  datasetId,
  datasetLabel,
  dataClass,
  productLabel,
  productKey,
  regionId,
  district,
  row,
  series,
  period,
  sourceUrl,
  onSelectPeriod,
}: EvidenceSheetProps) {
  // Both rows behind the change (shared lineage cache with the other evidence screens).
  const ids = row?.observationId ? [row.observationId, ...(row.previousObservationId ? [row.previousObservationId] : [])] : []
  const [lineage, previousLineage] = useLineages(datasetId, ids) as [UseQueryResult<LineageOut>?, UseQueryResult<LineageOut>?]
  const sourcesRef = useRef<HTMLElement>(null)

  if (!district) {
    return (
      <div className={styles.sheetEmpty}>
        <Mezon size="compact" state="kutish" />
        <p>Tumanni xaritada yoki jadvalda tanlang: qiymat, oldingi kuzatuvdan o‘zgarish va manba satri shu yerda ochiladi.</p>
      </div>
    )
  }

  // Mezon (decision 74): «tanlash» once a district is chosen, «dalil tayyor» only when the chosen week's source row has
  // loaded with real data, «kutish» otherwise (no row that week, no source row to read, an error). Its «Dalilni ochish»
  // brings the source rows into view and focus.
  const mezon: MezonState = !row?.observationId ? 'kutish' : lineage?.data ? 'dalil_tayyor' : lineage?.isError ? 'kutish' : 'tanlash'
  const openSources = () => {
    const el = sourcesRef.current
    if (!el) return
    el.scrollIntoView?.({ block: 'nearest' })
    el.focus()
  }

  const title = `${productLabel}, ${district.label}`
  // The figure, the change and the chart share one basis: the district's series in its published unit, or all in the
  // snapshot unit.
  const published = publishedBasis(series)
  const value = row ? displayValue(row, published) : null
  const change = row ? displayChange(row, published) : null

  return (
    <Swap swapKey={`${district.soato}:${period}`} token="panel">
      <article className={styles.sheet} aria-labelledby="evidence-title">
        <header className={styles.sheetHeader}>
          <div className={styles.sheetHeading}>
            <h2 id="evidence-title" className={styles.sheetTitle}>
              {title}
            </h2>
            <Mezon size="compact" state={mezon} selectionKey={district.soato} onOpenEvidence={mezon === 'dalil_tayyor' ? openSources : undefined} />
          </div>
          <div className={styles.sheetMeta}>
            <DataClassBadge value={dataClass} size="sm" />
            <span>{datasetLabel}</span>
          </div>
        </header>

        {!row || !value ? (
          <p className={styles.muted}>Bu tumanda tanlangan haftada kuzatuv yo‘q.</p>
        ) : (
          <>
            <div className={styles.figure}>
              <span className={styles.figureValue}>{formatPrice(value.value)}</span>
              <span className={styles.figureUnit}>{value.unit}</span>
              <span className={styles.figureDate}>{formatDayUz(row.sourceDate ?? row.period)}</span>
            </div>
            {change ? (
              <div className={styles.changeBlock}>
                <p className={styles.changeLine} data-direction={change.direction}>
                  <span aria-hidden="true">{DIRECTION_MARK[change.direction]} </span>
                  <strong aria-hidden="true">
                    {formatChange(change.value)} {change.basis === 'published' ? change.unit.replace(/\/.*$/, '') : change.unit}
                  </strong>
                  <span className={styles.visuallyHidden}>{changeSpoken(change)}</span>
                  <span className={styles.changeSince}> · oldingi kuzatuv {formatDayUz(row.previousSourceDate ?? row.previousPeriod)}</span>
                </p>
                <p className={styles.caption}>
                  Farq: <Rounded value={change.value} unit={change.unit} /> {change.unit} ({BASIS_TEXT[change.basis]});{' '}
                  {ROUNDING_RULE}.
                  {row.missingPeriods ? ` Oraliqda ${row.missingPeriods} davr kuzatilmagan.` : ''}
                </p>
                {change.basis === 'published' && row.change ? (
                  <p className={styles.caption}>
                    Snapshot birligida: <Rounded value={row.change} unit={row.unit ?? ''} /> {row.unit}
                  </p>
                ) : null}
                <HypothesisEntry scope={caseScope({ datasetId, datasetLabel, dataClass, productLabel, productKey, regionId, district, row, change })} />
              </div>
            ) : (
              <p className={styles.caption}>Bu tumanning birinchi kuzatilgan davri: oldingi qiymat yo‘q.</p>
            )}

            {series.length > 1 ? <SeriesChart series={series} published={published} period={period} unit={value.unit} label={title} onSelectPeriod={onSelectPeriod} /> : null}
            <p className={styles.caption}>Nuqtalar — kuzatilgan haftalar; ular orasidagi kunlar kuzatilmagan.</p>

            <section ref={sourcesRef} tabIndex={-1} className={styles.sources} aria-label="Manba">
              <h3 className={styles.sourcesTitle}>Manba</h3>
              <dl className={styles.facts}>
                <dt>Manba</dt>
                <dd>
                  {datasetLabel} {sourceUrl ? <SourceLink url={row.sourceUrl ?? sourceUrl} label="sayt" /> : null}
                </dd>
                <dt>Tuman</dt>
                <dd>
                  {row.district} <span className={styles.mono}>{row.soato ? `SOATO ${row.soato}` : ''}</span>
                </dd>
                {row.sourceColumn ? (
                  <>
                    <dt>Manbadagi nom</dt>
                    <dd>{row.sourceColumn}</dd>
                  </>
                ) : null}
                <dt>Davr</dt>
                <dd>
                  {row.sourceDate && row.sourceDate !== row.period
                    ? `manba sanasi ${formatDate(row.sourceDate)}; tahlilda ${formatDate(row.period)} dan boshlanadigan hafta`
                    : `${formatDate(row.period)} dan boshlanadigan davr`}
                </dd>
              </dl>

              {!lineage ? (
                <Notice tone="info" live="off" title="Asl manba satri hali mavjud emas">
                  Xizmat bu qiymat uchun kuzatuv identifikatorini bermadi, shuning uchun manba satri ochilmaydi.
                </Notice>
              ) : lineage.isPending ? (
                <Skeleton shape="block" height="6rem" />
              ) : lineage.isError ? (
                <Notice tone="warning" live="off" title="Manba satri ochilmadi">
                  {problemMessage(lineage.error)}
                </Notice>
              ) : (
                <>
                  <SourceRow title={`Joriy kuzatuv · ${formatDate(row.sourceDate ?? row.period)}`} lineage={lineage.data} published={row.publishedValue} />
                  {previousLineage?.data ? (
                    <SourceRow
                      title={`Oldingi kuzatuv · ${formatDate(row.previousSourceDate ?? row.previousPeriod)}`}
                      lineage={previousLineage.data}
                      published={row.previousPublishedValue}
                    />
                  ) : null}
                  {previousLineage?.data && change ? (
                    <RowCheck current={lineage.data} previous={previousLineage.data} row={row} change={change} />
                  ) : null}
                </>
              )}
            </section>
          </>
        )}
      </article>
    </Swap>
  )
}
