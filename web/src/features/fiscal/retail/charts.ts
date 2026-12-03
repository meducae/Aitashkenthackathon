/**
 * The price-history chart of /chakana: the unit shelf price per branch or catalogue (only rows in the price series),
 * promotion days as hollow points, and days without data (a failed collection or a partial listing) as a neutral
 * band: a gap in the data, never drawn as a stockout or a zero.
 */
import type { ChartTheme } from '../../../charts/theme'
import { formatNumber } from '../../../lib/format'
import { STATE, type HistoryPoint } from './model'

/** At most this many entities are drawn; the table below the chart lists all. */
export const MAX_ENTITIES = 8

export function historyOption(
  points: readonly HistoryPoint[],
  entities: readonly string[],
  gaps: readonly string[],
  unit: string,
  theme: ChartTheme,
  base: object,
): object {
  return {
    ...base,
    grid: { left: 8, right: 16, top: 28, bottom: 8, containLabel: true },
    legend: { top: 0, type: 'scroll', textStyle: { color: theme.textMuted } },
    tooltip: {
      trigger: 'item',
      formatter: (p: { seriesName: string; value: [string, number | null, string, string] }) =>
        `${p.seriesName}<br/>${p.value[0]}<br/>${p.value[1] === null ? '—' : `${formatNumber(p.value[1], 2)} ${unit}`}` +
        `${p.value[3] ? ' · aksiya' : ''}<br/>${STATE[p.value[2]]?.label ?? p.value[2]}`,
    },
    xAxis: { type: 'time', axisLabel: { color: theme.textMuted }, axisLine: { lineStyle: { color: theme.axis } } },
    yAxis: {
      type: 'value',
      scale: true,
      name: unit,
      nameTextStyle: { color: theme.textMuted },
      axisLabel: { color: theme.textMuted },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    series: entities.map((entity, i) => {
      const color = theme.categorical[i % theme.categorical.length]
      return {
        name: entity,
        type: 'line',
        showSymbol: true,
        symbolSize: 5,
        connectNulls: false,
        lineStyle: { width: 1.5 },
        color,
        data: points
          .filter((p) => p.entity === entity)
          .map((p) => ({
            value: [p.date, p.inSeries ? p.unitPrice : null, p.status, p.promotion ? 'promo' : ''],
            symbol: p.promotion ? 'emptyCircle' : 'circle',
          })),
        ...(i === 0 && gaps.length
          ? {
              markArea: {
                silent: true,
                itemStyle: { color: theme.roles.muted, opacity: 0.18 },
                data: gaps.map((day) => [{ xAxis: `${day}T00:00:00` }, { xAxis: `${day}T23:59:59` }]),
              },
            }
          : {}),
      }
    }),
  }
}
