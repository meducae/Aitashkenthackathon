/**
 * ECharts options of the workspace: the observed series with the event (region 2), observed against expected change
 * (region 2) and the factor decomposition (region 5). Pure builders over API values.
 *
 * - Observed prices are the solid primary line; a missing day stays a gap.
 * - The explanation engine publishes an event-level expected change with its prediction interval, not a per-date path
 *   (contract: ExpectedMovement). So expected is drawn only as that interval against the observed change, in percent,
 *   and never as an invented line over the price chart.
 * - A factor (exchange rate, wholesale price) has its own axis and unit below the prices: never on the price scale.
 * - The waterfall is drawn only for a decomposition the API marks valid, in additive log points.
 */
import type { ChartTheme } from '../../charts/theme'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'

export interface ObservedPoint {
  date: string
  /** Null for a period without an observation: drawn as a gap, never interpolated. */
  value: number | null
  /** The stored observation behind the value; a click opens its lineage. None for a computed point. */
  observation_id: string | null
}

/** One step of an expected path from a model run, in the observed series' unit; nulls are not drawn. */
export interface ExpectedStep {
  date: string
  value: number | null
  low: number | null
  high: number | null
}

export interface EventMarker {
  date: string
  kind: string
  label: string
}

export interface FactorLine {
  label: string
  unit: string
  points: readonly { date: string; value: number }[]
}

export interface ObservedSeriesInput {
  observed: readonly ObservedPoint[]
  markers: readonly EventMarker[]
  /** The event's observation window, shaded. */
  window: { start: string; end: string } | null
  unit: string
  /** One economic factor shown under the prices on its own axis, or none. */
  factor: FactorLine | null
  /** The model's expected path with its band (same run and unit as the observed values), or none. */
  expectedPath?: readonly ExpectedStep[] | null
  /** Legend names; the defaults suit a price series. */
  names?: { observed: string; expected: string; band: string }
}

const day = (iso: string) => formatDate(iso)
const num = (v: unknown, decimals = 2) => (typeof v === 'number' && Number.isFinite(v) ? formatNumber(v, decimals) : '–')
const pad = (n: number) => String(n).padStart(2, '0')
/** ECharts parses '2026-11-03' as local midnight, so the label reads the local date back (toISOString would give the day before east of UTC). */
export const timeLabel = (v: number) => {
  const d = new Date(v)
  return day(`${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`)
}

export function buildObservedSeries(input: ObservedSeriesInput, theme: ChartTheme, base: object): object {
  const { observed, markers, window, unit, factor } = input
  const names = input.names ?? { observed: 'Kuzatilgan narx', expected: 'Kutilgan', band: 'Kutilgan oraliq' }
  const expectedPath = input.expectedPath ?? []
  const withExpected = expectedPath.some((s) => s.value !== null)
  const withBand = expectedPath.some((s) => s.low !== null && s.high !== null)
  const withFactor = factor !== null && factor.points.length > 0
  const grids = withFactor
    ? [
        { id: 'g:price', left: 72, right: 16, top: 32, height: '56%' },
        { id: 'g:factor', left: 72, right: 16, top: '76%', bottom: 24 },
      ]
    : [{ id: 'g:price', left: 72, right: 16, top: 32, bottom: 24 }]
  const xAxis = (gridIndex: number, id: string, showLabels: boolean) => ({
    id,
    gridIndex,
    type: 'time',
    axisLine: { lineStyle: { color: theme.axis } },
    axisLabel: { show: showLabels, color: theme.textMuted, hideOverlap: true, formatter: timeLabel },
    splitLine: { show: false },
  })
  const bandOf = (s: ExpectedStep) => (s.low !== null && s.high !== null ? s : null)
  const series: object[] = []
  if (withBand) {
    // The band as a floating area: an invisible line at the lower bound, then the band's height stacked on it.
    series.push(
      {
        id: 'expected-band-base',
        type: 'line',
        stack: 'expected-band',
        stackStrategy: 'all',
        silent: true,
        symbol: 'none',
        connectNulls: false,
        lineStyle: { opacity: 0 },
        tooltip: { show: false },
        data: expectedPath.map((s) => [s.date, bandOf(s)?.low ?? null]),
      },
      {
        id: 'expected-band',
        type: 'line',
        name: names.band,
        stack: 'expected-band',
        stackStrategy: 'all',
        silent: true,
        symbol: 'none',
        connectNulls: false,
        lineStyle: { opacity: 0 },
        itemStyle: { color: theme.roles.benchmark },
        areaStyle: { color: theme.roles.benchmark, opacity: 0.18 },
        tooltip: { show: false },
        data: expectedPath.map((s) => {
          const b = bandOf(s)
          return [s.date, b ? (b.high as number) - (b.low as number) : null]
        }),
      },
    )
  }
  if (withExpected) {
    series.push({
      id: 'expected',
      type: 'line',
      name: names.expected,
      connectNulls: false,
      showSymbol: false,
      lineStyle: { color: theme.roles.benchmark, width: 2, type: 'dashed' },
      itemStyle: { color: theme.roles.benchmark },
      data: expectedPath.map((s) => [s.date, s.value]),
    })
  }
  series.push(
    {
      id: 'observed',
      type: 'line',
      name: names.observed,
      connectNulls: false,
      data: observed.map((p) => [p.date, p.value]),
      showSymbol: observed.length <= 120,
      symbolSize: 6,
      lineStyle: { color: theme.roles.primary, width: 2 },
      itemStyle: { color: theme.roles.primary },
      emphasis: { focus: 'none', scale: 1.6 },
      markArea: window
        ? {
            silent: true,
            data: [
              [
                { name: 'Hodisa oynasi', xAxis: window.start, itemStyle: { color: theme.warning, opacity: 0.08 }, label: { color: theme.textMuted, fontSize: 12, position: 'insideTop' } },
                { xAxis: window.end },
              ],
            ],
          }
        : { data: [] },
      markLine: {
        silent: true,
        symbol: 'none',
        lineStyle: { color: theme.textMuted, type: 'dotted' },
        // Along the line, so markers a few days apart never print over each other.
        label: { position: 'insideEndTop', color: theme.textMuted, fontSize: 11, formatter: (p: { name?: string }) => p.name ?? '' },
        data: markers.map((m) => ({ name: m.label, xAxis: m.date })),
      },
    },
  )
  if (withFactor) {
    series.push({
      id: 'factor',
      type: 'line',
      name: factor.label,
      xAxisIndex: 1,
      yAxisIndex: 1,
      data: factor.points.map((p) => [p.date, p.value]),
      showSymbol: false,
      lineStyle: { color: theme.roles.control, width: 1.5 },
      itemStyle: { color: theme.roles.control },
    })
  }
  return {
    ...base,
    grid: grids,
    legend: {
      // Right-aligned: the price axis names its unit at the top left.
      top: 0,
      right: 16,
      textStyle: { color: theme.textMuted, fontSize: 12 },
      data: [names.observed, ...(withExpected ? [names.expected] : []), ...(withBand ? [names.band] : []), ...(withFactor ? [factor.label] : [])],
    },
    tooltip: {
      ...(base as { tooltip: object }).tooltip,
      trigger: 'axis',
      valueFormatter: (v: unknown) => num(v),
    },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    xAxis: withFactor ? [xAxis(0, 'x:date', false), xAxis(1, 'x:factor', true)] : [xAxis(0, 'x:date', true)],
    yAxis: [
      {
        id: 'y:price',
        gridIndex: 0,
        type: 'value',
        scale: true,
        name: unit,
        nameTextStyle: { color: theme.textMuted, fontSize: 12, align: 'left' },
        axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v) },
        splitLine: { lineStyle: { color: theme.grid } },
      },
      ...(withFactor
        ? [
            {
              id: 'y:factor',
              gridIndex: 1,
              type: 'value',
              scale: true,
              name: factor.unit,
              nameTextStyle: { color: theme.textMuted, fontSize: 12, align: 'left' },
              axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v) },
              splitLine: { lineStyle: { color: theme.grid } },
            },
          ]
        : []),
    ],
    series,
  }
}

export interface MovementComparison {
  /** Observed change over the model's window, percent. */
  observed_pct: number
  expected_pct: number
  low_pct: number
  high_pct: number
  /** Nominal interval level as a fraction (0.95); a property of the interval, not of any finding. */
  level: number
  residual_pct: number | null
}

/**
 * Two rows on one percent axis: the expected change as its prediction interval with the point estimate, and the
 * observed change. The gap between them is the residual the API states.
 */
export function buildMovementComparison(m: MovementComparison, theme: ChartTheme, base: object): object {
  const levelText = `${formatNumber(m.level * 100)} %`
  const rows = ['Kutilgan', 'Kuzatilgan']
  return {
    ...base,
    // Room above the interval bar for its bounds label.
    grid: { left: 96, right: 24, top: 28, bottom: 32 },
    tooltip: { show: false },
    yAxis: { id: 'y:row', type: 'category', data: rows, inverse: true, axisLabel: { color: theme.text }, axisLine: { lineStyle: { color: theme.axis } }, axisTick: { show: false } },
    xAxis: {
      id: 'x:pct',
      type: 'value',
      scale: true,
      name: '%',
      nameTextStyle: { color: theme.textMuted, fontSize: 12 },
      axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v, 1) },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    series: [
      // The interval as a floating bar: an invisible base at the lower bound, then the interval's width.
      { id: 'interval-base', type: 'bar', stack: 'pi', stackStrategy: 'all', silent: true, barWidth: 14, itemStyle: { color: 'transparent' }, data: [m.low_pct, null] },
      {
        id: 'interval',
        type: 'bar',
        stack: 'pi',
        stackStrategy: 'all',
        silent: true,
        barWidth: 14,
        name: `Bashorat oralig‘i (${levelText})`,
        itemStyle: { color: theme.roles.benchmark, opacity: 0.22 },
        data: [m.high_pct - m.low_pct, null],
        label: {
          show: true,
          position: 'insideTop',
          distance: -16,
          // Full strength: the bar's own fill is translucent, its label must not be.
          opacity: 1,
          color: theme.textMuted,
          fontSize: 12,
          formatter: () => `${levelText} oraliq: ${formatPercent(m.low_pct, 1)} … ${formatPercent(m.high_pct, 1)}`,
        },
      },
      {
        id: 'points',
        type: 'scatter',
        silent: true,
        symbolSize: 10,
        data: [
          { value: [m.expected_pct, 'Kutilgan'], itemStyle: { color: theme.roles.benchmark }, symbol: 'diamond' },
          { value: [m.observed_pct, 'Kuzatilgan'], itemStyle: { color: theme.roles.primary }, symbol: 'circle' },
        ],
        label: {
          show: true,
          position: 'right',
          color: theme.text,
          fontSize: 12,
          formatter: (p: { value: [number, string] }) => formatPercent(p.value[0], 1),
        },
      },
    ],
  }
}

export interface FactorContribution {
  factor: string
  label: string
  /** Additive contribution in log points (100 × Δlog). */
  log_points: number
  /** The API's contribution as a percent change, for the label. */
  pct: number | null
}

export interface Decomposition {
  /** The observed move in log points (100 × ln(1 + R/100)). */
  total_log_points: number
  total_pct: number
  contributions: readonly FactorContribution[]
  /** What the measured factors leave unexplained, in log points, and as the API's percent. */
  unexplained_log_points: number
  unexplained_pct: number | null
}

export type WaterfallKind = 'factor' | 'unexplained' | 'total'

/**
 * Waterfall bars: each factor floats from the running total, then the unexplained remainder, then the total from zero.
 * Log points add up exactly (Δlog observed = Σ contributions + residual), percents do not.
 */
export function waterfallSteps(d: Decomposition): { label: string; base: number; height: number; value: number; pct: number | null; kind: WaterfallKind }[] {
  const steps: { label: string; base: number; height: number; value: number; pct: number | null; kind: WaterfallKind }[] = []
  let running = 0
  const push = (label: string, value: number, pct: number | null, kind: 'factor' | 'unexplained') => {
    const next = running + value
    steps.push({ label, base: Math.min(running, next), height: Math.abs(value), value, pct, kind })
    running = next
  }
  for (const c of d.contributions) push(c.label, c.log_points, c.pct, 'factor')
  push('Tushuntirilmagan qism', d.unexplained_log_points, d.unexplained_pct, 'unexplained')
  steps.push({ label: 'Kuzatilgan o‘zgarish', base: Math.min(0, d.total_log_points), height: Math.abs(d.total_log_points), value: d.total_log_points, pct: d.total_pct, kind: 'total' })
  return steps
}

const signed = (v: number, decimals = 2) => `${v > 0 ? '+' : ''}${formatNumber(v, decimals)}`

export function buildWaterfall(d: Decomposition, theme: ChartTheme, base: object): object {
  const steps = waterfallSteps(d)
  const colour = (kind: WaterfallKind) => (kind === 'total' ? theme.roles.primary : kind === 'unexplained' ? theme.roles.muted : theme.roles.benchmark)
  return {
    ...base,
    grid: { left: 160, right: 64, top: 12, bottom: 40 },
    tooltip: {
      ...(base as { tooltip: object }).tooltip,
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params: { dataIndex: number }[]) => {
        const s = steps[params[0]?.dataIndex ?? -1]
        if (!s) return ''
        return `${s.label}: ${signed(s.value)} log-punkt${s.pct === null ? '' : ` (${formatPercent(s.pct, 2)})`}`
      },
    },
    yAxis: {
      id: 'y:factor',
      type: 'category',
      inverse: true,
      data: steps.map((s) => s.label),
      axisLabel: { color: theme.text, width: 148, overflow: 'truncate' },
      axisLine: { lineStyle: { color: theme.axis } },
      axisTick: { show: false },
    },
    xAxis: {
      id: 'x:value',
      type: 'value',
      name: 'log-punkt',
      nameLocation: 'middle',
      nameGap: 26,
      nameTextStyle: { color: theme.textMuted, fontSize: 12 },
      axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v, 1) },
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
        data: steps.map((s) => ({ value: s.height, itemStyle: { color: colour(s.kind) } })),
        label: {
          show: true,
          position: 'right',
          color: theme.textMuted,
          fontSize: 12,
          formatter: (p: { dataIndex: number }) => {
            const s = steps[p.dataIndex]
            return s ? signed(s.value, 1) : ''
          },
        },
      },
    ],
  }
}

/** One simulated path from the server's counterfactual comparison: (day, cumulative % change from day 0). */
export interface SimPath {
  id: string
  label: string
  role: 'baseline' | 'scenario'
  /** (x, value): x is a day index from the scenario's day 0, or an ISO date; a null value is a gap. */
  points: readonly (readonly [number | string, number | null])[]
  /** Replicate band (a simulation range, not a prediction interval), aligned with points; null where a run has none. */
  low?: readonly (number | null)[] | null
  high?: readonly (number | null)[] | null
}

export interface SimAxis {
  /** 'day': days from the scenario's day 0; 'date': calendar periods. */
  x: 'day' | 'date'
  /** The value axis name, with its unit. */
  unit: string
  /** Appended to values in the tooltip (' %' for percent changes). */
  suffix?: string
}

const DAY_AXIS: SimAxis = { x: 'day', unit: '% (0-kundan)', suffix: ' %' }

/**
 * Simulated paths as the server returned them; the baseline dashed, a replicate band where the run has one, gaps where a
 * value is null. Every coordinate is the server's; nothing here is interpolated or derived from observed data.
 */
export function buildSimulatedPaths(paths: readonly SimPath[], theme: ChartTheme, base: object, axis: SimAxis = DAY_AXIS): object {
  const scenarios = paths.filter((p) => p.role === 'scenario')
  const colourOf = (p: SimPath) => (p.role === 'baseline' ? theme.roles.muted : theme.categorical[scenarios.indexOf(p) % theme.categorical.length])
  const series: object[] = []
  for (const p of paths) {
    const colour = colourOf(p)
    const lo = p.low
    const hi = p.high
    if (lo && hi && lo.length === p.points.length && hi.length === p.points.length) {
      const pair = (i: number) => (lo[i] !== null && hi[i] !== null ? [lo[i] as number, hi[i] as number] : null)
      series.push(
        {
          id: `${p.id}:band-base`,
          type: 'line',
          stack: `${p.id}:band`,
          stackStrategy: 'all',
          silent: true,
          symbol: 'none',
          connectNulls: false,
          lineStyle: { opacity: 0 },
          data: p.points.map(([x], i) => [x, pair(i)?.[0] ?? null]),
          tooltip: { show: false },
        },
        {
          id: `${p.id}:band`,
          type: 'line',
          stack: `${p.id}:band`,
          stackStrategy: 'all',
          silent: true,
          symbol: 'none',
          connectNulls: false,
          lineStyle: { opacity: 0 },
          areaStyle: { color: colour, opacity: 0.14 },
          // Stacked on the lower bound: the band's height at each point, drawn from the server's two bounds.
          data: p.points.map(([x], i) => {
            const b = pair(i)
            return [x, b ? b[1] - b[0] : null]
          }),
          tooltip: { show: false },
        },
      )
    }
    series.push({
      id: p.id,
      name: p.label,
      type: 'line',
      symbol: 'none',
      connectNulls: false,
      lineStyle: { color: colour, width: 2, type: p.role === 'baseline' ? 'dashed' : 'solid' },
      itemStyle: { color: colour },
      data: p.points.map(([x, v]) => [x, v]),
    })
  }
  const suffix = axis.suffix ?? ''
  return {
    ...base,
    grid: { left: 56, right: 24, top: 36, bottom: 40 },
    legend: { top: 0, textStyle: { color: theme.textMuted, fontSize: 12 }, data: paths.map((p) => p.label) },
    tooltip: { ...(base as { tooltip: object }).tooltip, trigger: 'axis', valueFormatter: (v: unknown) => (typeof v === 'number' ? `${formatNumber(v, 1)}${suffix}` : '–') },
    xAxis:
      axis.x === 'day'
        ? {
            id: 'x:day',
            type: 'value',
            name: 'kun',
            nameTextStyle: { color: theme.textMuted, fontSize: 12 },
            axisLabel: { color: theme.textMuted },
            axisLine: { lineStyle: { color: theme.axis } },
            splitLine: { show: false },
          }
        : {
            id: 'x:date',
            type: 'time',
            axisLabel: { color: theme.textMuted, hideOverlap: true, formatter: timeLabel },
            axisLine: { lineStyle: { color: theme.axis } },
            splitLine: { show: false },
          },
    yAxis: {
      id: 'y:value',
      type: 'value',
      scale: true,
      name: axis.unit,
      nameTextStyle: { color: theme.textMuted, fontSize: 12 },
      axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v, 1) },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    series,
  }
}
