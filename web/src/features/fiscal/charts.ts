/**
 * Pure mappings from fiscal analytics results to chart data and ECharts options: the reliability-state bars of the
 * integrity summary and the daily receipt-price series per branch. Every value is read from the server's result by
 * column name; nothing is computed here except grouping and ordering.
 */
import type { ChartTheme } from '../../charts/theme'
import { formatNumber } from '../../lib/format'
import { cell, STATE_ORDER, stateLook, stateRole, type ResultTableData } from './model'

/** At most this many branches are drawn in the series chart: the ones with the most receipt lines. */
export const MAX_BRANCHES = 8

type Row = unknown[]

export interface StateBar {
  state: string
  label: string
  receipts: number
  eligible: boolean
}

/** Reliability states with at least one receipt, in display order (`by_state` of the integrity summary). */
export function stateBars(byState: ResultTableData): StateBar[] {
  return (byState.rows as Row[])
    .map((row) => {
      const state = String(cell(byState, row, 'state'))
      return {
        state,
        label: stateLook(state).label,
        receipts: Number(cell(byState, row, 'receipts') ?? 0),
        eligible: cell(byState, row, 'eligible') === true,
      }
    })
    .filter((b) => b.receipts > 0)
    .sort((a, b) => STATE_ORDER.indexOf(a.state) - STATE_ORDER.indexOf(b.state))
}

export function stateColor(bar: StateBar, theme: ChartTheme): string {
  const role = stateRole(bar.state, bar.eligible)
  if (role === 'critical') return theme.critical
  if (role === 'caution') return theme.warning
  if (role === 'muted') return theme.roles.muted
  return theme.roles.primary
}

export function statesOption(bars: StateBar[], theme: ChartTheme, base: object): object {
  return {
    ...base,
    grid: { left: 8, right: 40, top: 4, bottom: 4, containLabel: true },
    xAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { color: theme.textMuted },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    yAxis: {
      type: 'category',
      inverse: true,
      data: bars.map((b) => b.label),
      axisLabel: { color: theme.text },
      axisLine: { lineStyle: { color: theme.axis } },
      axisTick: { show: false },
    },
    series: [
      {
        type: 'bar',
        barMaxWidth: 16,
        data: bars.map((b) => ({ value: b.receipts, itemStyle: { color: stateColor(b, theme), borderRadius: 2 } })),
        label: {
          show: true,
          position: 'right',
          color: theme.text,
          formatter: ({ value }: { value: number }) => formatNumber(value),
        },
      },
    ],
  }
}

export interface PricePoint {
  date: string
  entity: string
  min: number
  median: number
  max: number
  lines: number
}

/** The SKUs of the `daily` series table, first-seen order, with the server's label. */
export function seriesSkus(daily: ResultTableData): [string, string][] {
  const skus = new Map<string, string>()
  for (const row of daily.rows as Row[]) {
    const key = String(cell(daily, row, 'product_key'))
    if (!skus.has(key)) skus.set(key, String(cell(daily, row, 'product_label') ?? key))
  }
  return [...skus.entries()]
}

/** The day-and-branch points of one SKU. */
export function seriesPoints(daily: ResultTableData, sku: string): PricePoint[] {
  return (daily.rows as Row[])
    .filter((row) => cell(daily, row, 'product_key') === sku)
    .map((row) => ({
      date: String(cell(daily, row, 'obs_date')),
      entity: String(cell(daily, row, 'entity_id')),
      min: Number(cell(daily, row, 'price_min')),
      median: Number(cell(daily, row, 'price_median')),
      max: Number(cell(daily, row, 'price_max')),
      lines: Number(cell(daily, row, 'lines') ?? 0),
    }))
}

/** The price unit the server states for one SKU (e.g. "so‘m/kg"), or an empty string. */
export function seriesUnit(daily: ResultTableData, sku: string): string {
  const row = (daily.rows as Row[]).find((r) => cell(daily, r, 'product_key') === sku)
  return row ? String(cell(daily, row, 'price_unit') ?? '') : ''
}

/** Branches ordered by their receipt lines (most first; ties by code, so the order is stable). */
export function branchesByLines(points: readonly PricePoint[]): string[] {
  const lines = new Map<string, number>()
  for (const p of points) lines.set(p.entity, (lines.get(p.entity) ?? 0) + p.lines)
  return [...lines.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([e]) => e)
}

export function seriesOption(
  points: readonly PricePoint[],
  branches: readonly string[],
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
      formatter: (p: { seriesName: string; data: [string, number, number, number, number] }) =>
        `${p.seriesName}<br/>${p.data[0]}<br/>median ${formatNumber(p.data[1], 2)} · min ${formatNumber(p.data[2], 2)} · max ${formatNumber(p.data[3], 2)} ${unit}<br/>${p.data[4]} satr`,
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
    series: branches.map((entity, i) => ({
      name: entity,
      type: 'line',
      showSymbol: true,
      symbolSize: 6,
      connectNulls: false,
      lineStyle: { width: 1.5 },
      color: theme.categorical[i % theme.categorical.length],
      data: points.filter((p) => p.entity === entity).map((p) => [p.date, p.median, p.min, p.max, p.lines]),
    })),
  }
}
