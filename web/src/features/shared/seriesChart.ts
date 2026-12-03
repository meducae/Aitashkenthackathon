/** chart.v1 descriptors for observed series results (one dataset, one series, as the API returns them). */
import type { AnalyticResult, ChartDescriptor, ResultTable } from '../../api/generated/contracts'
import type { PriceSeries } from '../../charts/PriceChart'

/**
 * A chart.v1 line descriptor for an observed series table: the date dimension on x, each price measure on y (a range
 * series has its min and max columns). Count columns (integers: observations, entities) stay in the table.
 */
export function seriesChart(
  result: AnalyticResult,
  id: string,
  /** Axis name; the chart appends the column's unit ("Narx, so‘m/t"). */
  yLabel = 'Narx',
): { descriptor: ChartDescriptor; table: ResultTable } | null {
  // The observations contract names its table `series`; other results put the primary table first.
  const table = result.tables?.find((t) => t.name === 'series') ?? result.tables?.[0]
  if (!table || table.rows.length === 0) return null
  const x = table.columns.find((c) => c.role === 'dimension' && (c.type === 'date' || c.type === 'datetime'))
  const ys = table.columns.filter((c) => c.role === 'measure' && (c.type === 'decimal' || c.type === 'number'))
  if (!x || ys.length === 0) return null
  // Every period of the window is a row; one without observations has null prices (a gap). All gaps: nothing to draw.
  const yIdx = ys.map((c) => table.columns.indexOf(c))
  if (!table.rows.some((r) => yIdx.some((i) => r[i] !== null && r[i] !== undefined && r[i] !== ''))) return null
  const [first, ...rest] = ys.slice(0, 12)
  const spec = (c: typeof first, i: number) =>
    ({ y_column: c.name, label: c.label_uz, kind: 'line', role: i === 0 ? 'primary' : 'group' }) as const
  return {
    table,
    descriptor: {
      protocol_version: 'chart.v1',
      chart_type: 'line',
      title: result.title_uz,
      query_result_id: id,
      table: table.name,
      x_axis: { column: x.name, label: x.label_uz, scale: 'time' },
      y_axes: [{ column: first.name, label: yLabel, zero_based: false }],
      series: [spec(first, 0), ...rest.map((c, i) => spec(c, i + 1))],
    },
  }
}

/**
 * The same observed table as PriceChart series: its date column against each price column (the first primary, the
 * rest comparisons), periods without observations kept as gaps. Null when nothing was observed.
 */
export function priceSeries(result: AnalyticResult): PriceSeries[] | null {
  const table = result.tables?.find((t) => t.name === 'series') ?? result.tables?.[0]
  if (!table || table.rows.length === 0) return null
  const x = table.columns.find((c) => c.role === 'dimension' && (c.type === 'date' || c.type === 'datetime'))
  const ys = table.columns.filter((c) => c.role === 'measure' && (c.type === 'decimal' || c.type === 'number'))
  if (!x || ys.length === 0) return null
  const xi = table.columns.indexOf(x)
  const value = (v: unknown): number | null => {
    if (v === null || v === undefined || v === '') return null
    const n = Number(v)
    return Number.isFinite(n) ? n : null
  }
  const series = ys.slice(0, 12).map((c, i): PriceSeries => {
    const yi = table.columns.indexOf(c)
    return {
      id: c.name,
      label: c.label_uz,
      role: i === 0 ? 'primary' : 'comparison',
      points: table.rows.map((r) => ({ time: String(r[xi]).slice(0, 10), value: value(r[yi]) })),
    }
  })
  return series.some((s) => s.points.some((p) => p.value !== null)) ? series : null
}
