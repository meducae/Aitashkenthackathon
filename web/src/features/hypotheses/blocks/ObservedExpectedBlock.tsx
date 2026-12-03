/**
 * Observed against expected: the observed series solid, the model's expected path dashed with its band where the run
 * has one, the event window and markers, an optional economic factor on its own axis, and the model's end point as an
 * interval comparison. Without a defensible model the reason is shown and nothing expected is drawn. Shared by the
 * hypotheses workspace (region 2), /narx-izohi and the analyst's canvas.
 */
import { useMemo, useState } from 'react'
import { Chart } from '../../../charts/Chart'
import { Notice } from '../../../design-system/components'
import { formatDate, formatNumber, formatPercent } from '../../../lib/format'
import { DataClassBadge } from '../../shared/DataClassBadge'
import { buildMovementComparison, buildObservedSeries, type MovementComparison, type ObservedPoint } from '../charts'
import styles from '../HypothesesPage.module.css'
import { BlockHeading } from './BlockHeading'
import type { ExpectedEndPoint, ExpectedPathStep, FactorSeries, HeadingLevel, SeriesPoint } from './types'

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
  /** Called with a point's `ref` when it is chosen on the chart or in the table. */
  onSelectPoint?: (ref: string) => void
  selectedRef?: string | null
  height?: number
  title?: string
  headingLevel?: HeadingLevel
}

const PRICE_NAMES = { observed: 'Kuzatilgan', expected: 'Kutilgan', band: 'Kutilgan oraliq' }

export function ObservedExpectedBlock(props: ObservedExpectedBlockProps) {
  const { dataClass, unit, observed, expectedPath, expected, expectedUnavailableReason, window = null, factor = null, onSelectPoint, selectedRef = null } = props
  const points: ObservedPoint[] = useMemo(() => observed.map((p) => ({ date: p.date, value: p.value, observation_id: p.ref ?? null })), [observed])
  const markers = useMemo(() => (props.markers ?? []).map((m) => ({ date: m.date, kind: '', label: m.label })), [props.markers])
  const movement: MovementComparison | null =
    expected && expected.lowPct !== null && expected.highPct !== null && expected.level !== null
      ? { observed_pct: expected.observedPct, expected_pct: expected.expectedPct, low_pct: expected.lowPct, high_pct: expected.highPct, level: expected.level, residual_pct: expected.residualPct }
      : null
  const withPath = (expectedPath ?? []).some((s) => s.value !== null)
  const first = observed[0]?.date
  const last = observed.at(-1)?.date
  return (
    <div className={styles.block}>
      {props.title && <BlockHeading level={props.headingLevel}>{props.title}</BlockHeading>}
      <p className={styles.inline}>
        <DataClassBadge value={dataClass} size="sm" />
        {factor && <DataClassBadge value={factor.dataClass} size="sm" />}
        <span className={styles.muted}>
          {formatNumber(observed.filter((p) => p.value !== null).length)} ta kuzatuv · {unit}
        </span>
      </p>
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
              height={112}
              ariaLabel={`Kutilgan o‘zgarish ${formatPercent(movement.expected_pct, 1)}, ${formatNumber(movement.level * 100)} % bashorat oralig‘i ${formatPercent(movement.low_pct, 1)} dan ${formatPercent(movement.high_pct, 1)} gacha; kuzatilgan ${formatPercent(movement.observed_pct, 1)}; qoldiq ${formatPercent(movement.residual_pct, 1)}.`}
              deps={[movement]}
              build={(theme, base) => buildMovementComparison(movement, theme, base)}
            />
          )}
          <p className={styles.note}>
            {expected.baseDate && expected.endDate ? `${formatDate(expected.baseDate)} – ${formatDate(expected.endDate)} · ` : ''}
            kutilgan {formatPercent(expected.expectedPct, 2)}
            {movement ? ` (${formatNumber(movement.level * 100)} % oraliq ${formatPercent(movement.low_pct, 2)} … ${formatPercent(movement.high_pct, 2)})` : ''} · kuzatilgan{' '}
            {formatPercent(expected.observedPct, 2)} · qoldiq {formatPercent(expected.residualPct, 2)}
            {expected.residualZ != null ? `, z = ${formatNumber(expected.residualZ, 2)}` : ''}
            {expected.model ? ` · ${expected.model}` : ''}
            {expected.fitWindow ? ` · moslash oynasi ${formatDate(expected.fitWindow.start)} – ${formatDate(expected.fitWindow.end)}` : ''}. Qoldiq —
            mavjud omillar izohlamagan qism; u kelishuv yoki qonunbuzarlik isboti emas. Oraliq bashorat oralig‘i, hodisa ehtimoli emas.
          </p>
        </>
      )}
      <SeriesTable observed={observed} unit={unit} selectedRef={selectedRef} onSelect={onSelectPoint} />
    </div>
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
