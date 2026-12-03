/**
 * The unit's price decisions as bars: one bar per decision day, its height the change in percent, coloured up or down
 * from the chart theme (the market's own direction colours). Every bar is a stored decision; the table beside it keeps
 * the rows and their evidence.
 */
import { Chart } from '../../charts/Chart'
import { formatDate, formatPercent } from '../../lib/format'
import type { PriceDecision } from './api'

export function DecisionBars({ decisions }: { decisions: readonly PriceDecision[] }) {
  if (decisions.length === 0) return null
  const ups = decisions.filter((d) => d.direction === 'up').length
  return (
    <Chart
      ariaLabel={`Narx qarorlari: ${decisions.length} ta (oshish ${ups}, pasayish ${decisions.length - ups}), o‘zgarish foizda`}
      height={160}
      deps={[decisions]}
      build={(theme, base) => ({
        ...base,
        grid: { left: 8, right: 12, top: 12, bottom: 24, containLabel: true },
        xAxis: {
          type: 'category',
          data: decisions.map((d) => formatDate(d.obs_date)),
          axisLabel: { color: theme.textMuted, hideOverlap: true },
          axisTick: { show: false },
        },
        yAxis: {
          type: 'value',
          axisLabel: { color: theme.textMuted, formatter: (v: number) => `${v}%` },
          splitLine: { lineStyle: { color: theme.grid } },
        },
        tooltip: {
          trigger: 'item',
          formatter: (p: { dataIndex: number }) => {
            const d = decisions[p.dataIndex]
            return `${formatDate(d.obs_date)}<br/>${d.direction === 'up' ? '▲' : '▼'} ${formatPercent(d.change_pct, 2)}`
          },
        },
        series: [
          {
            type: 'bar',
            barMaxWidth: 14,
            data: decisions.map((d) => ({
              value: d.change_pct,
              itemStyle: { color: d.direction === 'up' ? theme.up : theme.down },
            })),
          },
        ],
      })}
    />
  )
}
