/**
 * ECharts options of the workspace: observed against expected price (region 2) and the factor decomposition
 * (region 5). Pure builders over API values; the page adapts the hypotheses contract into these inputs.
 *
 * - Observed is the solid primary line; expected is dashed with its interval as a band, drawn only when the API sends
 *   a fitted model (no defensible model: no expected series at all).
 * - The residual (observed − expected) has its own axis below, so it never shares a scale with prices.
 * - The waterfall is drawn only for a decomposition the API marks valid; otherwise the page shows a factor table.
 */
import { formatDate, formatNumber } from '../../lib/format'
import type { ChartTheme } from '../../charts/theme'

export interface ObservedPoint {
  date: string
  value: number | null
  /** The stored observation behind the value; a click opens its lineage. */
  observation_id: string | null
}

export interface ExpectedPoint {
  date: string
  value: number
  lower: number
  upper: number
}

export interface ExpectedSeries {
  points: readonly ExpectedPoint[]
  /** Nominal coverage of the interval, as a fraction (0.9 = 90 %); stated, never shown as a probability of a finding. */
  level: number
  /** method_id@version of the fitted model. */
  model: string
}

export interface EventMarker {
  date: string
  label: string
}

export interface ObservedExpectedInput {
  observed: readonly ObservedPoint[]
  expected: ExpectedSeries | null
  markers: readonly EventMarker[]
  /** The event's window, shaded. */
  window: { start: string; end: string } | null
  unit: string
}

const day = (iso: string) => formatDate(iso)
const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? formatNumber(v, 2) : '–')

/** observed − expected for each date that has both. */
export function residuals(observed: readonly ObservedPoint[], expected: ExpectedSeries | null): [string, number][] {
  if (!expected) return []
  const byDate = new Map(expected.points.map((p) => [p.date, p.value]))
  const out: [string, number][] = []
  for (const p of observed) {
    const e = byDate.get(p.date)
    if (p.value !== null && e !== undefined) out.push([p.date, p.value - e])
  }
  return out
}

export function buildObservedExpected(input: ObservedExpectedInput, theme: ChartTheme, base: object): object {
  const { observed, expected, markers, window, unit } = input
  const res = residuals(observed, expected)
  const withResidual = res.length > 0
  const grids = withResidual
    ? [
        { id: 'g:price', left: 72, right: 16, top: 28, height: '58%' },
        { id: 'g:residual', left: 72, right: 16, top: '74%', bottom: 28 },
      ]
    : [{ id: 'g:price', left: 72, right: 16, top: 28, bottom: 28 }]
  const xAxis = (gridIndex: number, id: string, showLabels: boolean) => ({
    id,
    gridIndex,
    type: 'time',
    axisLine: { lineStyle: { color: theme.axis } },
    axisLabel: { show: showLabels, color: theme.textMuted, hideOverlap: true, formatter: (v: number) => day(new Date(v).toISOString().slice(0, 10)) },
    splitLine: { show: false },
  })
  const band = expected?.points ?? []
  const series: object[] = []
  if (expected) {
    // The interval as a band: an invisible lower edge, then the interval width stacked on it.
    series.push(
      {
        id: 'interval-lower',
        type: 'line',
        name: 'interval-lower',
        stack: 'interval',
        data: band.map((p) => [p.date, p.lower]),
        lineStyle: { opacity: 0 },
        symbol: 'none',
        silent: true,
        tooltip: { show: false },
      },
      {
        id: 'interval-width',
        type: 'line',
        name: `Kutilgan oraliq (${formatNumber(expected.level * 100)} %)`,
        stack: 'interval',
        data: band.map((p) => [p.date, p.upper - p.lower]),
        lineStyle: { opacity: 0 },
        areaStyle: { color: theme.roles.benchmark, opacity: 0.14 },
        symbol: 'none',
        silent: true,
        tooltip: { show: false },
      },
      {
        id: 'expected',
        type: 'line',
        name: 'Kutilgan narx',
        data: band.map((p) => [p.date, p.value]),
        lineStyle: { color: theme.roles.benchmark, width: 1.5, type: 'dashed' },
        itemStyle: { color: theme.roles.benchmark },
        symbol: 'none',
      },
    )
  }
  series.push({
    id: 'observed',
    type: 'line',
    name: 'Kuzatilgan narx',
    data: observed.map((p) => [p.date, p.value]),
    connectNulls: false,
    showSymbol: observed.length <= 90,
    symbolSize: 5,
    lineStyle: { color: theme.roles.primary, width: 2 },
    itemStyle: { color: theme.roles.primary },
    markArea: window
      ? {
          silent: true,
          data: [[{ name: 'Hodisa', xAxis: window.start, itemStyle: { color: theme.warning, opacity: 0.08 }, label: { color: theme.textMuted, fontSize: 12 } }, { xAxis: window.end }]],
        }
      : { data: [] },
    markLine: {
      silent: true,
      symbol: 'none',
      lineStyle: { color: theme.textMuted, type: 'dotted' },
      label: { color: theme.textMuted, fontSize: 12, formatter: (p: { name?: string }) => p.name ?? '' },
      data: markers.map((m) => ({ name: m.label, xAxis: m.date })),
    },
  })
  if (withResidual) {
    series.push({
      id: 'residual',
      type: 'bar',
      name: 'Qoldiq (kuzatilgan − kutilgan)',
      xAxisIndex: 1,
      yAxisIndex: 1,
      data: res,
      barMaxWidth: 6,
      itemStyle: { color: theme.roles.muted },
    })
  }
  const expectedByDate = new Map(band.map((p) => [p.date, p]))
  return {
    ...base,
    grid: grids,
    legend: {
      top: 0,
      left: 72,
      textStyle: { color: theme.textMuted, fontSize: 12 },
      data: ['Kuzatilgan narx', ...(expected ? ['Kutilgan narx', `Kutilgan oraliq (${formatNumber(expected.level * 100)} %)`] : []), ...(withResidual ? ['Qoldiq (kuzatilgan − kutilgan)'] : [])],
    },
    tooltip: {
      ...(base as { tooltip: object }).tooltip,
      trigger: 'axis',
      // One readable line per measure; the band's lower edge and width are drawing aids, so their true bounds are
      // printed from the API values.
      formatter: (params: { axisValue?: number; seriesId?: string; value?: [string, number | null] }[]) => {
        const first = params[0]
        if (!first) return ''
        const date = Array.isArray(first.value) ? first.value[0] : ''
        const rows = [`<b>${day(date)}</b>`]
        const obs = params.find((p) => p.seriesId === 'observed')
        rows.push(`Kuzatilgan: ${obs && Array.isArray(obs.value) && obs.value[1] !== null ? `${num(obs.value[1])} ${unit}` : 'kuzatuv yo‘q'}`)
        const e = expectedByDate.get(date)
        if (e && expected) {
          rows.push(`Kutilgan: ${num(e.value)} ${unit}`)
          rows.push(`Oraliq (${formatNumber(expected.level * 100)} %): ${num(e.lower)} – ${num(e.upper)}`)
        }
        const r = params.find((p) => p.seriesId === 'residual')
        if (r && Array.isArray(r.value)) rows.push(`Qoldiq: ${num(r.value[1])} ${unit}`)
        return rows.join('<br/>')
      },
    },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    xAxis: withResidual ? [xAxis(0, 'x:date', false), xAxis(1, 'x:residual', true)] : [xAxis(0, 'x:date', true)],
    yAxis: [
      {
        id: 'y:price',
        gridIndex: 0,
        type: 'value',
        scale: true,
        name: unit,
        nameTextStyle: { color: theme.textMuted, fontSize: 12 },
        axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v) },
        splitLine: { lineStyle: { color: theme.grid } },
      },
      ...(withResidual
        ? [
            {
              id: 'y:residual',
              gridIndex: 1,
              type: 'value',
              name: 'Qoldiq',
              nameTextStyle: { color: theme.textMuted, fontSize: 12 },
              axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v) },
              splitLine: { lineStyle: { color: theme.grid } },
            },
          ]
        : []),
    ],
    series,
  }
}

export interface FactorContribution {
  factor: string
  label: string
  /** Contribution to the move, in the move's unit; positive raises the price. */
  value: number
  lower: number | null
  upper: number | null
}

export interface Decomposition {
  /** The move being decomposed (end − start), in `unit`. */
  total: number
  contributions: readonly FactorContribution[]
  /** What the measured factors leave unexplained: total − Σ contributions, as the API states it. */
  unexplained: number
  unit: string
}

/**
 * Waterfall bars: each factor floats from the running total, then the unexplained remainder, then the total. Returns
 * the invisible bases and the visible heights (absolute) with their sign, for a stacked bar chart.
 */
export function waterfallSteps(d: Decomposition): { label: string; base: number; height: number; value: number; kind: 'factor' | 'unexplained' | 'total' }[] {
  const steps: { label: string; base: number; height: number; value: number; kind: 'factor' | 'unexplained' | 'total' }[] = []
  let running = 0
  const push = (label: string, value: number, kind: 'factor' | 'unexplained') => {
    const next = running + value
    steps.push({ label, base: Math.min(running, next), height: Math.abs(value), value, kind })
    running = next
  }
  for (const c of d.contributions) push(c.label, c.value, 'factor')
  push('Tushuntirilmagan', d.unexplained, 'unexplained')
  steps.push({ label: 'Jami o‘zgarish', base: Math.min(0, d.total), height: Math.abs(d.total), value: d.total, kind: 'total' })
  return steps
}

export function buildWaterfall(d: Decomposition, theme: ChartTheme, base: object): object {
  const steps = waterfallSteps(d)
  const colour = (s: (typeof steps)[number]) =>
    s.kind === 'total' ? theme.roles.primary : s.kind === 'unexplained' ? theme.roles.muted : theme.roles.benchmark
  return {
    ...base,
    grid: { left: 140, right: 24, top: 12, bottom: 32 },
    tooltip: {
      ...(base as { tooltip: object }).tooltip,
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params: { dataIndex: number }[]) => {
        const s = steps[params[0]?.dataIndex ?? -1]
        return s ? `${s.label}: ${s.value > 0 ? '+' : ''}${num(s.value)} ${d.unit}` : ''
      },
    },
    yAxis: {
      id: 'y:factor',
      type: 'category',
      inverse: true,
      data: steps.map((s) => s.label),
      axisLabel: { color: theme.text },
      axisLine: { lineStyle: { color: theme.axis } },
    },
    xAxis: {
      id: 'x:value',
      type: 'value',
      name: d.unit,
      nameTextStyle: { color: theme.textMuted, fontSize: 12 },
      axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v) },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    series: [
      // stackStrategy 'all': a factor below zero floats from its base instead of restarting at zero.
      { id: 'base', type: 'bar', stack: 'w', stackStrategy: 'all', silent: true, itemStyle: { color: 'transparent' }, data: steps.map((s) => s.base), tooltip: { show: false } },
      {
        id: 'step',
        type: 'bar',
        stack: 'w',
        stackStrategy: 'all',
        barMaxWidth: 18,
        data: steps.map((s) => ({ value: s.height, itemStyle: { color: colour(s) } })),
        label: {
          show: true,
          position: 'right',
          color: theme.textMuted,
          fontSize: 12,
          formatter: (p: { dataIndex: number }) => {
            const s = steps[p.dataIndex]
            return s ? `${s.value > 0 ? '+' : ''}${num(s.value)}` : ''
          },
        },
      },
    ],
  }
}
