/**
 * The chosen entity's observed prices (solid) and the one-month scenario (dashed, from the base day's observed price to
 * the computed price one month later), each named in the legend and the caption. Temporary rendering until chart.v1
 * has a `scenario` series role (lead); then it moves to the shared ResultChart.
 */
import { Chart } from '../../charts/Chart'
import { formatDate, formatNumber } from '../../lib/format'
import { cellOf } from './model'
import type { EntityRow } from './priceScenario'
import type { ResultTable } from './types'
import styles from './Simulator.module.css'

const AFTER = '+1 oy'

export function PriceScenarioChart({
  lookback,
  row,
  entityLabel,
  observedLabel,
}: {
  lookback: ResultTable
  row: EntityRow
  entityLabel: string
  observedLabel: string
}) {
  const points = lookback.rows
    .map((r) => ({ date: String(cellOf(lookback, r, 'obs_date')).slice(0, 10), price: cellOf(lookback, r, 'price') }))
    .filter((p): p is { date: string; price: number } => typeof p.price === 'number')
  const dates = points.map((p) => p.date)
  const baseIndex = row.base_date ? dates.indexOf(row.base_date.slice(0, 10)) : -1
  const hasScenario = baseIndex >= 0 && row.scenario_price !== null
  const x = [...dates.map((d) => formatDate(d)), AFTER]
  const observedName = `Kuzatilgan narx · ${entityLabel}`
  const scenarioName = 'Bir oylik ssenariy (hisoblangan, shartli)'
  const unit = row.unit ?? ''

  return (
    <figure className={styles.figure}>
      <figcaption className={styles.figcaption}>
        <span className={styles.figTitle}>
          {entityLabel}: kuzatilgan narx va bir oylik ssenariy{unit ? `, ${unit}` : ''}
        </span>
      </figcaption>
      <Chart
        height={280}
        ariaLabel={`${observedName} (${observedLabel}), uzluksiz chiziq; ${hasScenario ? `${scenarioName}, uzuk chiziq` : 'ssenariy natijasi yo‘q'}`}
        deps={[lookback, row]}
        notMerge
        build={(theme, base) => ({
          ...base,
          grid: { left: 64, right: 16, top: 36, bottom: 28 },
          legend: { top: 0, left: 0, textStyle: { color: theme.text }, data: hasScenario ? [observedName, scenarioName] : [observedName] },
          xAxis: { type: 'category', data: x, boundaryGap: false, axisLabel: { color: theme.textMuted }, axisLine: { lineStyle: { color: theme.axis } } },
          yAxis: {
            type: 'value',
            scale: true,
            axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v) },
            splitLine: { lineStyle: { color: theme.grid } },
          },
          tooltip: { trigger: 'axis', valueFormatter: (v: unknown) => (typeof v === 'number' ? `${formatNumber(v, 2)} ${unit}` : '—') },
          series: [
            {
              id: 'observed',
              name: observedName,
              type: 'line',
              data: [...points.map((p) => p.price), null],
              showSymbol: points.length <= 40,
              symbolSize: 4,
              connectNulls: false,
              lineStyle: { color: theme.roles.primary, width: 2, type: 'solid' },
              itemStyle: { color: theme.roles.primary },
            },
            ...(hasScenario
              ? [
                  {
                    id: 'scenario',
                    name: scenarioName,
                    type: 'line',
                    data: x.map((_, i) => (i === baseIndex ? points[baseIndex].price : i === x.length - 1 ? row.scenario_price : null)),
                    connectNulls: true,
                    showSymbol: true,
                    symbolSize: 6,
                    lineStyle: { color: theme.roles.benchmark, width: 2, type: 'dashed' },
                    itemStyle: { color: theme.roles.benchmark },
                  },
                ]
              : []),
          ],
        })}
      />
      <p className={styles.note}>
        Uzluksiz chiziq: {observedLabel}. Uzuk chiziq: asos kunidagi kuzatilgan narxdan bir oylik shartli hisobgacha; bu
        prognoz emas, oraliq kunlar hisoblanmagan.
        {!hasScenario && ' Bu sotuvchi uchun ssenariy natijasi yo‘q (holat jadvalda).'}
      </p>
    </figure>
  )
}
