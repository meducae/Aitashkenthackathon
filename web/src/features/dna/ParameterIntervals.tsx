/**
 * Market DNA parameters of one unit as estimates with their 95 % intervals (directive 11 §11), one chart per unit so
 * an axis never mixes elasticities with percentages. A parameter that is not identifiable is listed as a labelled
 * gap, never drawn as a value. The profile table beside it stays the accessible source of every number.
 */
import { Chart } from '../../charts/Chart'
import type { ChartTheme } from '../../charts/theme'
import { formatNumber } from '../../lib/format'
import type { DnaParameterOut } from './api'
import { PARAMETER_STATUS_LABEL, parameterIntervals, type IntervalRow } from './model'
import styles from './DnaPage.module.css'

function colorFor(status: IntervalRow['status'], theme: ChartTheme): string {
  if (status === 'assumed_for_simulation') return theme.roles.scenario ?? theme.roles.muted
  if (status === 'observed') return theme.roles.benchmark
  return theme.roles.primary
}

export function ParameterIntervals({
  parameters,
  unit,
  title,
  zeroLine = false,
}: {
  parameters: readonly DnaParameterOut[]
  unit: string
  title: string
  zeroLine?: boolean
}) {
  const { rows, gaps } = parameterIntervals(parameters, unit)
  if (rows.length === 0 && gaps.length === 0) return null
  return (
    <figure className={styles.figure}>
      <figcaption className={styles.cardTitle}>{title}</figcaption>
      {rows.length > 0 && (
        <Chart
          ariaLabel={`${title}: ${rows.length} ta parametr, baho va 95 % oraliq`}
          height={56 + 30 * rows.length}
          deps={[rows, unit, zeroLine]}
          build={(theme, base) => ({
            ...base,
            grid: { left: 8, right: 24, top: 8, bottom: 24, containLabel: true },
            xAxis: {
              type: 'value',
              name: unit,
              nameLocation: 'end',
              scale: true,
              axisLabel: { color: theme.textMuted },
              splitLine: { lineStyle: { color: theme.grid } },
            },
            yAxis: {
              type: 'category',
              inverse: true,
              data: rows.map((r) => r.label),
              axisLabel: { color: theme.text, width: 220, overflow: 'truncate' },
            },
            tooltip: {
              trigger: 'item',
              formatter: (p: { dataIndex: number }) => {
                const r = rows[p.dataIndex]
                const interval = r.low === r.high ? 'oraliq yo‘q' : `95 %: ${formatNumber(r.low, 3)} … ${formatNumber(r.high, 3)}`
                return `${r.label}<br/>${formatNumber(r.value, 3)} ${unit} · ${interval}<br/>${PARAMETER_STATUS_LABEL[r.status]}`
              },
            },
            series: [
              {
                // A box from the lower to the upper bound with the estimate as its median: an interval bar that also
                // holds negative values (a stacked bar would start at zero).
                type: 'boxplot',
                layout: 'horizontal',
                boxWidth: [6, 10],
                data: rows.map((r) => ({
                  value: [r.low, r.low, r.value, r.high, r.high],
                  itemStyle: { color: theme.background, borderColor: colorFor(r.status, theme), borderWidth: 1.5 },
                })),
                markLine: zeroLine
                  ? { silent: true, symbol: 'none', data: [{ xAxis: 0 }], lineStyle: { color: theme.axis, type: 'dashed' } }
                  : undefined,
              },
              {
                type: 'scatter',
                symbolSize: 8,
                data: rows.map((r, i) => ({ value: [r.value, i], itemStyle: { color: colorFor(r.status, theme) } })),
              },
            ],
          })}
        />
      )}
      {gaps.length > 0 && (
        <ul className={styles.rows}>
          {gaps.map((g) => (
            <li key={g.id}>
              {g.label}: baholanmadi ({g.note})
            </li>
          ))}
        </ul>
      )}
    </figure>
  )
}
