/**
 * Simulated paths compared side by side: the baseline dashed, each scenario solid, the replicate band where a run
 * has one, gaps where a value is null. Always simulation output and labelled so: a reproduced path shows plausibility
 * under assumptions, never a cause or a forecast. One implementation for the simulator lab, the analyst's canvas and
 * the hypotheses counterfactual comparison (lead's decision); adapters map GET /simulation/runs/{id}/paths and the
 * counterfactual comparison onto these props.
 */
import { useState, type ReactNode } from 'react'
import { Chart } from '../../../charts/Chart'
import { formatDate, formatNumber } from '../../../lib/format'
import { DataClassBadge } from '../../shared/DataClassBadge'
import { SimLabel } from '../../simulator/parts'
import { buildSimulatedPaths, type SimPath } from '../charts'
import styles from '../HypothesesPage.module.css'
import { BlockHeading } from './BlockHeading'
import type { HeadingLevel, SimulationSeries } from './types'

export interface SimulationComparisonBlockProps {
  series: readonly SimulationSeries[]
  /** 'day': days from the scenario's day 0; 'date': calendar periods (ISO dates). */
  x: 'day' | 'date'
  /** The value axis with its unit ("% (bazaviy davrdan)", "so‘m/birlik"). */
  unit: string
  /** What the shaded band is, as the server labels it (a replicate range, never a prediction interval). */
  intervalLabel?: string | null
  notes?: readonly string[]
  /** The host's own detail under the chart (fit table, run links). */
  footer?: ReactNode
  height?: number
  title?: string
  headingLevel?: HeadingLevel
}

const percent = (unit: string) => unit.trim().startsWith('%')

export function SimulationComparisonBlock({ series, x, unit, intervalLabel, notes = [], footer, height = 300, title, headingLevel }: SimulationComparisonBlockProps) {
  const paths: SimPath[] = series.map((s) => ({
    id: s.id,
    label: s.label,
    role: s.role,
    points: s.points.map((p) => [p.x, p.value] as const),
    low: s.points.some((p) => p.low != null) ? s.points.map((p) => p.low ?? null) : null,
    high: s.points.some((p) => p.high != null) ? s.points.map((p) => p.high ?? null) : null,
  }))
  const withBand = paths.some((p) => p.low && p.high)
  const axis = { x, unit, suffix: percent(unit) ? ' %' : '' }
  return (
    <div className={styles.block}>
      {title && <BlockHeading level={headingLevel}>{title}</BlockHeading>}
      <p className={styles.inline}>
        <SimLabel />
        <DataClassBadge value="simulation_output" size="sm" />
      </p>
      {series.length === 0 ? (
        <p className={styles.muted}>Taqqoslash uchun simulyatsiya yo‘li yo‘q.</p>
      ) : (
        <Chart
          height={height}
          ariaLabel={`Simulyatsiya yo‘llari, ${unit}: ${series.map((s) => s.label).join(', ')}. Qiymatlar quyidagi jadvalda.`}
          deps={[series, x, unit]}
          build={(theme, base) => buildSimulatedPaths(paths, theme, base, axis)}
        />
      )}
      {withBand && intervalLabel && <p className={styles.note}>Soyali hudud: {intervalLabel} (simulyatsiya takrorlari oralig‘i, bashorat oralig‘i emas).</p>}
      {notes.length > 0 && (
        <ul className={styles.list}>
          {notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
      {series.length > 0 && <PathsTable series={series} x={x} unit={unit} />}
      {footer}
    </div>
  )
}

/** The same values as a table, one row per point and a column per path: the chart's accessible equivalent. */
function PathsTable({ series, x, unit }: { series: readonly SimulationSeries[]; x: 'day' | 'date'; unit: string }) {
  const [open, setOpen] = useState(false)
  const keys = [...new Set(series.flatMap((s) => s.points.map((p) => String(p.x))))]
  if (x === 'day') keys.sort((a, b) => Number(a) - Number(b))
  else keys.sort()
  const lookup = series.map((s) => new Map(s.points.map((p) => [String(p.x), p])))
  const cell = (v: number | null | undefined) => (v == null ? '–' : formatNumber(v, 2))
  return (
    <details open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className={styles.muted}>Qiymatlar jadvali ({formatNumber(keys.length)})</summary>
      {open && (
        <div className={styles.frame} role="region" aria-label="Simulyatsiya qiymatlari" tabIndex={0}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">{x === 'day' ? 'Kun' : 'Davr'}</th>
                {series.map((s) => (
                  <th key={s.id} scope="col" className={styles.num}>
                    {s.label}, {unit}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {keys.map((k) => (
                <tr key={k}>
                  <th scope="row">{x === 'day' ? formatNumber(Number(k)) : formatDate(k)}</th>
                  {lookup.map((m, i) => {
                    const p = m.get(k)
                    return (
                      <td key={series[i].id} className={styles.num}>
                        {cell(p?.value)}
                        {p?.low != null && p.high != null ? <span className={styles.muted}> ({cell(p.low)} … {cell(p.high)})</span> : null}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  )
}
