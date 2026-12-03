/**
 * Observed against expected: the observed series solid, the model's expected path dashed with its band where the run
 * has one, the event window and markers, an optional economic factor on its own axis, and the model's end point as an
 * interval comparison. Without a defensible model the reason is shown and nothing expected is drawn. Shared by the
 * hypotheses workspace (region 2), /narx-izohi and the analyst's canvas.
 */
import { useMemo, useState } from 'react'
import { Chart } from '../../../charts/Chart'
import { PriceChart, type PriceMarker, type PriceSeries } from '../../../charts/PriceChart'
import { Notice } from '../../../design-system/components'
import { formatDate, formatNumber, formatPercent } from '../../../lib/format'
import { DATA_CLASS_LABELS_UZ, isDataClass } from '../../shared/dataClass'
import { DataClassBadge } from '../../shared/DataClassBadge'
import { buildMovementComparison, buildObservedSeries, type MovementComparison, type ObservedPoint } from '../charts'
import styles from '../HypothesesPage.module.css'
import { BlockHeading } from './BlockHeading'
import type { ChartDisclosure, ExpectedEndPoint, ExpectedPathStep, FactorSeries, HeadingLevel, QualityMarkerLike, SeriesPoint } from './types'

export interface ObservedExpectedBlockProps {
  dataClass: string
  /** The unit of `observed` and `expectedPath` (a price unit, or "% (bazaviy davrga nisbatan)"). */
  unit: string
  observed: readonly SeriesPoint[]
  expectedPath?: readonly ExpectedPathStep[] | null
  expected?: ExpectedEndPoint | null
  expectedUnavailableReason?: string | null
  window?: { start: string; end: string } | null
  markers?: readonly { date: string; label: string }[]
  factor?: FactorSeries | null
  /** Source, frequency, period and availability cut, stated beside the unit (directive 11 §20). */
  disclosure?: ChartDisclosure | null
  /** Observations data quality excluded, limited or reviewed: listed by date, never drawn as prices. */
  qualityMarkers?: readonly QualityMarkerLike[]
  /** Every marker in the window before the server's cap. */
  qualityTotal?: number
  /** Called with a point's `ref` when it is chosen on the chart or in the table (a quality marker's observation too). */
  onSelectPoint?: (ref: string) => void
  selectedRef?: string | null
  height?: number
  title?: string
  headingLevel?: HeadingLevel
}

const PRICE_NAMES = { observed: 'Kuzatilgan', expected: 'Kutilgan', band: 'Kutilgan oraliq' }
const FREQ_UZ = { day: 'kunlik', week: 'haftalik', month: 'oylik' } as const

export function ObservedExpectedBlock(props: ObservedExpectedBlockProps) {
  const { dataClass, unit, observed, expectedPath, expected, expectedUnavailableReason, window = null, factor = null, onSelectPoint, selectedRef = null, disclosure = null } = props
  const points: ObservedPoint[] = useMemo(() => observed.map((p) => ({ date: p.date, value: p.value, observation_id: p.ref ?? null })), [observed])
  const markers = useMemo(() => (props.markers ?? []).map((m) => ({ date: m.date, kind: '', label: m.label })), [props.markers])
  const movement: MovementComparison | null =
    expected && expected.lowPct !== null && expected.highPct !== null && expected.level !== null
      ? { observed_pct: expected.observedPct, expected_pct: expected.expectedPct, low_pct: expected.lowPct, high_pct: expected.highPct, level: expected.level, residual_pct: expected.residualPct }
      : null
  const withPath = (expectedPath ?? []).some((s) => s.value !== null)
  const first = observed[0]?.date
  const last = observed.at(-1)?.date
  // PriceChart (lazy, lightweight-charts): observed, the expected path and its band edges as dashed lines (the band
  // varies by period), the event window as an episode, event and data-quality markers by date.
  const priceSeries = useMemo<PriceSeries[]>(() => {
    const out: PriceSeries[] = [{ id: 'observed', label: PRICE_NAMES.observed, role: 'primary', points: observed.map((p) => ({ time: p.date, value: p.value })) }]
    const path = expectedPath ?? []
    if (path.some((s) => s.value !== null)) {
      out.push({ id: 'expected', label: PRICE_NAMES.expected, role: 'expected', points: path.map((p) => ({ time: p.date, value: p.value })) })
      if (path.some((p) => p.low !== null && p.high !== null)) {
        out.push({ id: 'expected_low', label: `${PRICE_NAMES.band}, quyi`, role: 'expected', points: path.map((p) => ({ time: p.date, value: p.low })) })
        out.push({ id: 'expected_high', label: `${PRICE_NAMES.band}, yuqori`, role: 'expected', points: path.map((p) => ({ time: p.date, value: p.high })) })
      }
    }
    return out
  }, [observed, expectedPath])
  const priceMarkers = useMemo<PriceMarker[]>(
    () => [
      // The shaded window already marks its first and last day: a marker there only stacks labels on its edges.
      ...markers
        .filter((m) => !window || (m.date !== window.start && m.date !== window.end))
        .map((m, i) => ({ id: `event:${i}`, time: m.date, kind: 'event' as const, label: m.label })),
      ...(props.qualityMarkers ?? []).map((m) => ({ id: `dq:${m.observation_id}`, time: m.date, kind: 'data_quality' as const, label: m.label_uz })),
    ],
    [markers, props.qualityMarkers, window],
  )
  // Prices in the thousands read without decimals; percentages and small prices keep two.
  const decimals = observed.every((p) => p.value === null || Math.abs(p.value) >= 1000) ? 0 : 2
  return (
    <div className={styles.block}>
      {props.title && <BlockHeading level={props.headingLevel}>{props.title}</BlockHeading>}
      <p className={styles.inline}>
        <DataClassBadge value={dataClass} size="sm" />
        {factor && <DataClassBadge value={factor.dataClass} size="sm" />}
        <span className={styles.muted}>
          {/* Plotted grid periods, not rows: a period can hold several observations (dna's panel meta says "ta davr" too). */}
          {formatNumber(observed.filter((p) => p.value !== null).length)} ta davr · {unit}
          {disclosure &&
            ` · manba ${disclosure.source}${disclosure.freq ? ` · ${FREQ_UZ[disclosure.freq]}` : ''}${disclosure.period ? ` · ${formatDate(disclosure.period.start)} – ${formatDate(disclosure.period.end)}` : ''}${disclosure.asOf ? ` · ${formatDate(disclosure.asOf)} holatiga` : ''}`}
        </span>
      </p>
      {!factor ? (
        <PriceChart
          title={props.title ?? 'Kuzatilgan va kutilgan narx'}
          showTitle={false}
          series={priceSeries}
          unit={unit}
          disclosure={{
            source: disclosure?.source ?? 'manba ko‘rsatilmagan',
            frequency: disclosure?.freq ? FREQ_UZ[disclosure.freq] : 'model davrlari bo‘yicha',
            dataClass: isDataClass(dataClass) ? DATA_CLASS_LABELS_UZ[dataClass] : dataClass,
          }}
          episodes={window ? [{ id: 'window', from: window.start, to: window.end, label: 'Hodisa oynasi' }] : []}
          markers={priceMarkers}
          onMarkerSelect={(m) => {
            if (onSelectPoint && m.id.startsWith('dq:')) onSelectPoint(m.id.slice(3))
          }}
          decimals={decimals}
          height={props.height ?? 320}
        />
      ) : (
      <Chart
        height={props.height ?? (factor ? 400 : 340)}
        ariaLabel={`Kuzatilgan qiymatlar${withPath ? ' va kutilgan yo‘l oralig‘i bilan' : ''}: ${formatNumber(observed.length)} ta nuqta${first && last ? `, ${formatDate(first)} – ${formatDate(last)}` : ''}${window ? `; hodisa oynasi ${formatDate(window.start)} – ${formatDate(window.end)}` : ''}. Qiymatlar quyidagi jadvalda.`}
        deps={[points, markers, factor, window?.start, window?.end, unit, expectedPath]}
        build={(theme, base) => buildObservedSeries({ observed: points, markers, window, unit, factor, expectedPath, names: PRICE_NAMES }, theme, base)}
        events={
          onSelectPoint
            ? {
                click: (params) => {
                  const p = params as { seriesId?: string; dataIndex?: number }
                  const ref = p.seriesId === 'observed' && typeof p.dataIndex === 'number' ? points[p.dataIndex]?.observation_id : null
                  if (ref) onSelectPoint(ref)
                },
              }
            : undefined
        }
      />
      )}
      {expected === null || expected === undefined ? (
        expectedUnavailableReason ? (
          <Notice tone="info" title="Kutilgan qiymat ko‘rsatilmaydi">
            {expectedUnavailableReason}
          </Notice>
        ) : null
      ) : (
        <>
          {movement && (
            <Chart
              height={128}
              ariaLabel={`Kutilgan o‘zgarish ${formatPercent(movement.expected_pct, 1)}, ${formatNumber(movement.level * 100)} % bashorat oralig‘i ${formatPercent(movement.low_pct, 1)} dan ${formatPercent(movement.high_pct, 1)} gacha; kuzatilgan ${formatPercent(movement.observed_pct, 1)}; qoldiq ${formatPercent(movement.residual_pct, 1)}.`}
              deps={[movement]}
              build={(theme, base) => buildMovementComparison(movement, theme, base)}
            />
          )}
          <p className={styles.note}>
            {movement ? 'Qoldiq' : `Kutilgan ${formatPercent(expected.expectedPct, 2)}, kuzatilgan ${formatPercent(expected.observedPct, 2)}; qoldiq`} {formatPercent(expected.residualPct, 2)}
            {expected.residualZ != null ? ` (z = ${formatNumber(expected.residualZ, 2)})` : ''} — omillar izohlamagan qism, kelishuv yoki
            qonunbuzarlik isboti emas.
          </p>
          <p className={styles.muted}>
            {expected.baseDate && expected.endDate ? `${formatDate(expected.baseDate)} – ${formatDate(expected.endDate)}` : ''}
            {movement ? ` · ${formatNumber(movement.level * 100)} % bashorat oralig‘i, hodisa ehtimoli emas` : ''}
            {expected.model ? (
              <>
                {' · '}
                <span title={expected.modelRef ?? undefined}>{expected.model}</span>
              </>
            ) : null}
            {expected.training
              ? ` · o‘qitish: bazaviy davr ${formatDate(expected.training.end)} gacha${expected.training.periods != null ? `, ${formatNumber(expected.training.periods)} davr` : ''}`
              : ''}
          </p>
        </>
      )}
      {(props.qualityMarkers?.length ?? 0) > 0 && (
        <QualityMarkers markers={props.qualityMarkers ?? []} total={props.qualityTotal ?? 0} selectedRef={selectedRef} onSelect={onSelectPoint} />
      )}
      <SeriesTable observed={observed} unit={unit} selectedRef={selectedRef} onSelect={onSelectPoint} />
    </div>
  )
}

/** Data quality in the shown window, by date: what was excluded or limited and why; each opens its source row. */
function QualityMarkers({
  markers,
  total,
  selectedRef,
  onSelect,
}: {
  markers: readonly QualityMarkerLike[]
  total: number
  selectedRef: string | null
  onSelect?: (ref: string) => void
}) {
  const excluded = markers.filter((m) => m.excluded).length
  return (
    <details>
      <summary className={styles.muted}>
        Ma’lumot sifati belgilari ({total > markers.length ? `${formatNumber(markers.length)} / ${formatNumber(total)}` : formatNumber(markers.length)}
        {excluded > 0 ? `, ${formatNumber(excluded)} tasi hisobdan chiqarilgan` : ''})
      </summary>
      <ul className={styles.list} aria-label="Ma’lumot sifati belgilari">
        {markers.map((m) => (
          <li key={m.observation_id} aria-current={m.observation_id === selectedRef ? 'true' : undefined}>
            {formatDate(m.date)} · {m.label_uz}
            {m.excluded ? ' · hisobdan chiqarilgan, narx sifatida chizilmaydi' : ''}{' '}
            {onSelect && (
              <button type="button" className={styles.chip} onClick={() => onSelect(m.observation_id)}>
                Manba qatori
              </button>
            )}
          </li>
        ))}
      </ul>
    </details>
  )
}

/** The same points as a table: the chart's accessible equivalent, and a keyboard path to each source row. */
function SeriesTable({ observed, unit, selectedRef, onSelect }: { observed: readonly SeriesPoint[]; unit: string; selectedRef: string | null; onSelect?: (ref: string) => void }) {
  const [open, setOpen] = useState(false)
  return (
    <details open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className={styles.muted}>Qiymatlar jadvali ({formatNumber(observed.length)})</summary>
      {open && (
        <div className={styles.frame} role="region" aria-label="Kuzatuvlar jadvali" tabIndex={0}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">Sana</th>
                <th scope="col" className={styles.num}>
                  Qiymat, {unit}
                </th>
                {onSelect && <th scope="col">Manba</th>}
              </tr>
            </thead>
            <tbody>
              {observed.map((p, i) => (
                <tr key={`${p.date}:${p.ref ?? i}`} data-selected={(p.ref != null && p.ref === selectedRef) || undefined}>
                  <th scope="row">{formatDate(p.date)}</th>
                  <td className={styles.num}>{p.value === null ? '–' : formatNumber(p.value, 2)}</td>
                  {onSelect && (
                    <td>
                      {p.ref ? (
                        <button type="button" className={styles.chip} onClick={() => onSelect(p.ref as string)}>
                          Manba qatori
                        </button>
                      ) : (
                        <span className={styles.muted}>—</span>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  )
}
