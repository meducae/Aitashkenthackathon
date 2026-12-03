/**
 * Chart descriptor (chart.v1) + result table -> ECharts option. Pure and unit-tested.
 *
 * The descriptor never carries numbers: every value plotted here is read from the result table the server returned
 * for `query_result_id`. Columns are looked up by name; a missing column is an error, not a silent empty series.
 * Axes keep their units, time axes stay time axes, and price levels are not forced to start at zero unless the
 * descriptor asks for it (the axis says where it starts).
 */
import type { Annotation, ChartDescriptor, ResultColumn, SeriesSpec } from '../api/generated/contracts'
import { formatDate, formatNumber } from '../lib/format'
import { DATE_LABEL_HALF, labelSlotsFor, xAxisLabelDensity, type ChartSize } from './axisLabels'
import type { ChartTheme } from './theme'

export interface TableLike {
  columns: ResultColumn[]
  rows: unknown[][]
}

export class ChartBuildError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ChartBuildError'
  }
}

type Row = unknown[]

function colIndex(table: TableLike, name: string): number {
  const i = table.columns.findIndex((c) => c.name === name)
  if (i < 0) throw new ChartBuildError(`Natijada "${name}" ustuni yo‘q`)
  return i
}

function column(table: TableLike, name: string): ResultColumn {
  return table.columns[colIndex(table, name)]
}

function toNumber(v: unknown): number | null {
  if (v === null || v === undefined || v === '') return null
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : null
}

function decimalsFor(col: ResultColumn): number {
  if (col.type === 'integer') return 0
  if (col.unit === '%' || col.unit === 'foiz punkti') return 1
  return 0
}

export function formatValue(value: unknown, col: ResultColumn): string {
  if (value === null || value === undefined) return '–'
  if (col.type === 'date' || col.type === 'datetime') return formatDate(String(value))
  if (col.type === 'string' || col.type === 'boolean') return String(value)
  const n = toNumber(value)
  if (n === null) return '–'
  const d = Math.abs(n) < 10 && col.type === 'number' && col.unit !== '%' ? 2 : decimalsFor(col)
  const unit = col.unit ? ` ${col.unit}` : ''
  return `${formatNumber(n, d)}${unit}`
}

function roleColor(theme: ChartTheme, role: string | undefined, index: number): string | undefined {
  if (!role || role === 'primary') return index === 0 ? theme.roles.primary : undefined
  return theme.roles[role as keyof ChartTheme['roles']]
}

function xValue(v: unknown, isTime: boolean): string | number | null {
  if (v === null || v === undefined) return null
  if (isTime) return String(v)
  return typeof v === 'number' ? v : String(v)
}

interface BuiltSeries {
  name: string
  role?: string
  points: [string | number | null, number | null][]
  spec: SeriesSpec
}

function splitSeries(table: TableLike, spec: SeriesSpec, xIdx: number, isTime: boolean): BuiltSeries[] {
  const yIdx = colIndex(table, spec.y_column)
  const yCol = table.columns[yIdx]
  const baseName = spec.label ?? yCol.label_uz
  if (!spec.group_by) {
    return [
      {
        name: baseName,
        role: spec.role,
        spec,
        points: table.rows.map((r: Row) => [xValue(r[xIdx], isTime), toNumber(r[yIdx])]),
      },
    ]
  }
  const gIdx = colIndex(table, spec.group_by)
  const groups = new Map<string, BuiltSeries>()
  for (const r of table.rows) {
    const key = String(r[gIdx] ?? '–')
    let s = groups.get(key)
    if (!s) {
      s = { name: key, role: spec.role, spec, points: [] }
      groups.set(key, s)
    }
    s.points.push([xValue(r[xIdx], isTime), toNumber(r[yIdx])])
  }
  return [...groups.values()]
}

const NO_MARKERS = { markLine: { data: [] }, markArea: { data: [] }, markPoint: { data: [] } }

function markers(annotations: Annotation[] | undefined, theme: ChartTheme, table: TableLike, xName: string) {
  if (!annotations?.length) return NO_MARKERS
  const xIdx = colIndex(table, xName)
  const present = new Set(table.rows.map((r) => String(r[xIdx])))
  const lines: object[] = []
  const areas: object[] = []
  const points: object[] = []
  const color = (sev: string) => (sev === 'significant' ? theme.critical : sev === 'notable' ? theme.warning : theme.textMuted)
  for (const a of annotations) {
    if (!present.has(a.x)) throw new ChartBuildError(`Izoh nuqtasi "${a.x}" natijada yo‘q`)
    if (a.kind === 'vline') {
      lines.push({ xAxis: a.x, label: { formatter: a.label, color: color(a.severity ?? 'info') }, lineStyle: { color: color(a.severity ?? 'info'), type: 'dashed' } })
    } else if (a.kind === 'band') {
      areas.push([{ xAxis: a.x, name: a.label, itemStyle: { color: theme.grid, opacity: 0.6 } }, { xAxis: a.x_end ?? a.x }])
    } else {
      let y: number | null = null
      if (a.y_column) {
        const yIdx = colIndex(table, a.y_column)
        const row = table.rows.find((r) => String(r[xIdx]) === a.x)
        y = row ? toNumber(row[yIdx]) : null
      }
      points.push({ coord: [a.x, y], value: a.label, symbol: 'circle', symbolSize: 9, itemStyle: { color: color(a.severity ?? 'info') }, label: { show: false } })
    }
  }
  return {
    markLine: lines.length ? { symbol: 'none', silent: true, data: lines } : NO_MARKERS.markLine,
    markArea: areas.length ? { silent: true, data: areas } : NO_MARKERS.markArea,
    markPoint: points.length ? { data: points } : NO_MARKERS.markPoint,
  }
}

function axisName(col: ResultColumn, label?: string | null): string {
  const base = label ?? col.label_uz
  return col.unit ? `${base}, ${col.unit}` : base
}

/** Build the ECharts option. `base` is the themed base option from theme.ts. */
export function buildOption(descriptor: ChartDescriptor, table: TableLike, theme: ChartTheme, base: object, size?: ChartSize): object {
  const type = descriptor.chart_type
  const xCol = column(table, descriptor.x_axis.column)
  const xIdx = colIndex(table, descriptor.x_axis.column)
  const isTime = descriptor.x_axis.scale === 'time' || xCol.type === 'date' || xCol.type === 'datetime'

  if (type === 'heatmap') return heatmap(descriptor, table, theme, base)
  if (type === 'boxplot') return boxplot(descriptor, table, theme, base)
  if (type === 'region_map' || type === 'network') {
    throw new ChartBuildError(`"${type}" grafigi ushbu ko‘rinishda alohida komponent orqali chiziladi`)
  }

  const yAxes = descriptor.y_axes.map((ax, i) => {
    const col = column(table, ax.column)
    return {
      id: `y:${ax.column}`,
      type: ax.scale === 'log' ? 'log' : 'value',
      name: axisName(col, ax.label),
      nameTextStyle: { color: theme.textMuted, align: i === 0 ? 'left' : 'right' },
      scale: ax.zero_based !== true,
      position: i === 0 ? 'left' : 'right',
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { show: i === 0, lineStyle: { color: theme.grid } },
      axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v, Math.abs(v) < 10 ? 2 : 0) },
    }
  })

  const series: object[] = []
  let colorIndex = 0
  for (const spec of descriptor.series) {
    for (const s of splitSeries(table, spec, xIdx, isTime)) {
      const color = roleColor(theme, s.role, colorIndex) ?? theme.categorical[colorIndex % theme.categorical.length]
      colorIndex += 1
      const kind = type === 'bar' || type === 'histogram' || type === 'stacked_bar' || (type === 'volume' && spec.kind !== 'line')
        ? 'bar'
        : spec.kind === 'scatter' || type === 'scatter'
          ? 'scatter'
          : spec.kind === 'bar'
            ? 'bar'
            : 'line'
      // A scenario path is computed, not observed: dashed beside the observed (solid) series.
      const dashed = s.role === 'benchmark' || s.role === 'control' || s.role === 'scenario'
      // Identity of a line across updates: its column and its group. Same id -> the line morphs; a new id enters.
      const id = `${spec.y_column}:${s.name}`
      series.push({
        id,
        type: kind,
        name: s.name,
        data: s.points,
        yAxisIndex: spec.axis === 'right' && yAxes.length > 1 ? 1 : 0,
        showSymbol: kind === 'scatter' || s.points.length <= 40,
        symbolSize: kind === 'scatter' ? 6 : 4,
        connectNulls: false,
        smooth: false,
        stack: type === 'stacked_bar' ? 'total' : undefined,
        barMaxWidth: 28,
        itemStyle: { color, borderRadius: kind === 'bar' ? [2, 2, 0, 0] : 0 },
        lineStyle: { color, width: s.role === 'muted' ? 1 : 2, type: dashed ? 'dashed' : 'solid' },
        areaStyle: spec.kind === 'area' ? { color, opacity: 0.12 } : undefined,
        emphasis: { focus: 'series' },
        // Markers are always stated (empty when there are none): merge mode would otherwise keep the old ones.
        ...(series.length === 0 ? markers(descriptor.annotations, theme, table, descriptor.x_axis.column) : NO_MARKERS),
      })
      if (spec.band) {
        const [lo, hi] = spec.band as [string, string]
        const loIdx = colIndex(table, lo)
        const hiIdx = colIndex(table, hi)
        const stack = `band-${spec.y_column}`
        series.push({
          id: `${id}:band-lo`, type: 'line', name: `${s.name} (quyi)`, stack, silent: true, symbol: 'none', lineStyle: { opacity: 0 },
          data: table.rows.map((r) => [xValue(r[xIdx], isTime), toNumber(r[loIdx])]), tooltip: { show: false },
        })
        series.push({
          id: `${id}:band`, type: 'line', name: `${s.name} (oraliq)`, stack, silent: true, symbol: 'none', lineStyle: { opacity: 0 },
          areaStyle: { color, opacity: 0.14 }, tooltip: { show: false },
          data: table.rows.map((r) => {
            const l = toNumber(r[loIdx])
            const h = toNumber(r[hiIdx])
            return [xValue(r[xIdx], isTime), l === null || h === null ? null : h - l]
          }),
        })
      }
    }
  }

  const visibleSeries = series.filter((s) => !(s as { silent?: boolean }).silent)
  const xType = isTime ? 'time' : descriptor.x_axis.scale === 'linear' ? 'value' : 'category'
  const xDensity = xAxisLabelDensity(xType, table.rows.length, size?.labelSlots ?? labelSlotsFor(0))
  const barLike = type === 'bar' || type === 'histogram' || type === 'stacked_bar' || type === 'volume'
  const columnsByLabel = new Map<string, ResultColumn>()
  for (const spec of descriptor.series) columnsByLabel.set(spec.y_column, column(table, spec.y_column))

  return {
    ...base,
    // With a legend on the first line, the plot starts lower so the y-axis name sits under the legend, not on it.
    grid: {
      left: 8,
      // A time axis keeps half a date label of room on the right, so the last date is never clipped.
      right: yAxes.length > 1 ? 8 : isTime ? DATE_LABEL_HALF : 16,
      top: visibleSeries.length > 1 ? 56 : 36,
      bottom: isTime && table.rows.length > 60 ? 56 : 24,
      containLabel: true,
    },
    // Only the drawn series are listed (a band's helper series are not), on one scrollable line so a narrow chart never
    // wraps the legend into the plot.
    legend: visibleSeries.length > 1
      ? {
          show: true, type: 'scroll', top: 0, left: 0, icon: 'roundRect', itemWidth: 12, itemHeight: 3, textStyle: { color: theme.text },
          data: visibleSeries.map((v) => (v as { name: string }).name),
        }
      : { show: false },
    tooltip: {
      ...(base as { tooltip?: object }).tooltip,
      trigger: type === 'scatter' ? 'item' : 'axis',
      axisPointer: { type: 'line', lineStyle: { color: theme.crosshair }, label: { show: false } },
      formatter: (params: unknown) => tooltipHtml(params, descriptor, table, isTime),
    },
    xAxis: {
      id: `x:${descriptor.x_axis.column}`,
      type: xType,
      // Dates label themselves; a name at the end of a time axis would only be clipped on a narrow chart.
      name: isTime ? undefined : (descriptor.x_axis.label ?? undefined),
      axisLine: { lineStyle: { color: theme.axis } },
      axisTick: { show: false },
      // About one date per 88 px of chart width (axisLabels.ts): no overlapping dates on a phone or in an inspector.
      ...xDensity,
      axisLabel: {
        ...xDensity.axisLabel,
        color: theme.textMuted,
        formatter: isTime ? (v: number) => formatDate(new Date(v).toISOString().slice(0, 10)) : undefined,
      },
      splitLine: { show: false },
      // A boolean boundaryGap is valid on category axes only (ECharts warns otherwise); time and value axes get a small
      // percentage margin when they carry bars, so the first and last bars are not cut in half.
      ...(xType === 'category' ? { boundaryGap: barLike } : barLike ? { boundaryGap: ['2%', '2%'] } : {}),
    },
    yAxis: yAxes,
    dataZoom: isTime && table.rows.length > 60
      ? [
          { id: 'zoom-inside', type: 'inside', filterMode: 'none' },
          { id: 'zoom-slider', type: 'slider', height: 18, bottom: 8, borderColor: theme.grid, fillerColor: 'rgba(0,0,0,0.04)', handleSize: '80%', showDetail: false },
        ]
      : [],
    series,
  }
}

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] as string)
}

function tooltipHtml(params: unknown, descriptor: ChartDescriptor, table: TableLike, isTime: boolean): string {
  const list = (Array.isArray(params) ? params : [params]) as { seriesName: string; value: unknown; marker: string; axisValue?: unknown }[]
  if (!list.length) return ''
  const first = list[0]
  const xRaw = Array.isArray(first.value) ? first.value[0] : first.axisValue
  const xLabel = isTime ? formatDate(typeof xRaw === 'number' ? new Date(xRaw).toISOString().slice(0, 10) : String(xRaw)) : String(xRaw)
  const lines = [`<div style="font-weight:600;margin-bottom:4px">${escapeHtml(xLabel)}</div>`]
  for (const p of list) {
    if (p.seriesName.endsWith('(quyi)') || p.seriesName.endsWith('(oraliq)')) continue
    const spec = descriptor.series.find((s) => s.label === p.seriesName) ?? descriptor.series[0]
    const col = table.columns.find((c) => c.name === spec.y_column)
    const y = Array.isArray(p.value) ? p.value[1] : p.value
    const formatted = col ? formatValue(y, col) : String(y)
    lines.push(`<div>${p.marker}${escapeHtml(p.seriesName)}: <b>${escapeHtml(formatted)}</b></div>`)
  }
  return lines.join('')
}

function heatmap(descriptor: ChartDescriptor, table: TableLike, theme: ChartTheme, base: object): object {
  const xName = descriptor.x_axis.column
  const yName = descriptor.y_axes[0].column
  const vName = descriptor.series[0].y_column
  const xIdx = colIndex(table, xName)
  const yIdx = colIndex(table, yName)
  const vIdx = colIndex(table, vName)
  const vCol = table.columns[vIdx]
  const xs = [...new Set(table.rows.map((r) => String(r[xIdx])))]
  const ys = [...new Set(table.rows.map((r) => String(r[yIdx])))]
  const values = table.rows.map((r) => toNumber(r[vIdx])).filter((v): v is number => v !== null)
  const min = Math.min(...values, 0)
  const max = Math.max(...values, 0)
  const diverging = min < 0 && max > 0
  const css = getComputedStyle(document.documentElement)
  const div = ['--tz-chart-div-neg', '--tz-chart-div-mid', '--tz-chart-div-pos'].map((n) => css.getPropertyValue(n).trim())
  const bound = diverging ? Math.max(Math.abs(min), Math.abs(max)) : max
  return {
    ...base,
    grid: { left: 8, right: 16, top: 16, bottom: 56, containLabel: true },
    tooltip: {
      ...(base as { tooltip?: object }).tooltip,
      trigger: 'item',
      formatter: (p: { value: [number, number, number] }) =>
        `${escapeHtml(xs[p.value[0]])} · ${escapeHtml(ys[p.value[1]])}<br/><b>${escapeHtml(formatValue(p.value[2], vCol))}</b>`,
    },
    xAxis: { id: `x:${xName}`, type: 'category', data: xs, axisLabel: { color: theme.textMuted, rotate: xs.length > 8 ? 45 : 0 }, axisTick: { show: false } },
    yAxis: { id: `y:${yName}`, type: 'category', data: ys, axisLabel: { color: theme.textMuted }, axisTick: { show: false } },
    visualMap: {
      id: 'scale',
      min: diverging ? -bound : min, max: bound, calculable: true, orient: 'horizontal', left: 'center', bottom: 0,
      itemHeight: 120, textStyle: { color: theme.textMuted },
      inRange: { color: diverging ? div : theme.sequential },
    },
    series: [{
      id: `heatmap:${vName}`,
      type: 'heatmap',
      name: descriptor.series[0].label ?? vCol.label_uz,
      data: table.rows.map((r) => [xs.indexOf(String(r[xIdx])), ys.indexOf(String(r[yIdx])), toNumber(r[vIdx])]),
      label: { show: xs.length * ys.length <= 100, formatter: (p: { value: number[] }) => formatNumber(p.value[2], 2), fontSize: 10 },
      itemStyle: { borderColor: theme.background || '#fff', borderWidth: 1 },
    }],
  }
}

function boxplot(descriptor: ChartDescriptor, table: TableLike, theme: ChartTheme, base: object): object {
  const xIdx = colIndex(table, descriptor.x_axis.column)
  const need = ['min', 'q1', 'median', 'q3', 'max'].map((n) => colIndex(table, n))
  const unitCol = table.columns[need[2]]
  return {
    ...base,
    grid: { left: 8, right: 16, top: 24, bottom: 24, containLabel: true },
    tooltip: {
      ...(base as { tooltip?: object }).tooltip,
      trigger: 'item',
      formatter: (p: { name: string; value: number[] }) => {
        const [, mn, q1, md, q3, mx] = p.value
        const f = (v: number) => escapeHtml(formatValue(v, unitCol))
        return `<b>${escapeHtml(p.name)}</b><br/>maks ${f(mx)}<br/>Q3 ${f(q3)}<br/>mediana ${f(md)}<br/>Q1 ${f(q1)}<br/>min ${f(mn)}`
      },
    },
    xAxis: { id: `x:${descriptor.x_axis.column}`, type: 'category', data: table.rows.map((r) => String(r[xIdx])), axisLabel: { color: theme.textMuted }, axisTick: { show: false } },
    yAxis: { id: 'y:box', type: 'value', scale: true, name: axisName(unitCol, descriptor.y_axes[0].label), splitLine: { lineStyle: { color: theme.grid } }, axisLabel: { color: theme.textMuted } },
    series: [{
      id: 'boxplot',
      type: 'boxplot',
      name: descriptor.series[0].label ?? unitCol.label_uz,
      data: table.rows.map((r) => need.map((i) => toNumber(r[i]))),
      itemStyle: { color: theme.background || '#fff', borderColor: theme.roles.primary },
    }],
  }
}
