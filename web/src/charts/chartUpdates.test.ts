// @vitest-environment jsdom
/**
 * Chart data transitions against real ECharts (SSR renderer, no canvas): an update keeps the lines it still has and
 * removes the ones it no longer has. Merge mode alone kept stale series, axes and markers (a range -> single switch
 * left the old max line on the chart).
 */
import { describe, expect, it } from 'vitest'
import type { ChartDescriptor, ResultTable } from '../api/generated/contracts'
import { buildOption } from './buildOption'
import { REPLACE_MERGE } from './Chart'
import { echarts } from './echarts'
import { baseOption, type ChartTheme } from './theme'

const theme = {
  text: '#111', textMuted: '#555', axis: '#999', grid: '#eee', crosshair: '#777', background: '#fff',
  critical: '#c00', warning: '#a60', sequential: ['#eee', '#333'],
  categorical: ['#123', '#456', '#789', '#abc'],
  roles: { primary: '#123', group: '#456', benchmark: '#789', control: '#abc', muted: '#ccc' },
} as unknown as ChartTheme

const COLS = {
  period: { name: 'period', type: 'date', role: 'dimension', label_uz: 'Sana' },
  value: { name: 'value', type: 'decimal', role: 'measure', label_uz: 'Narx', unit: 'so‘m/t' },
  value_min: { name: 'value_min', type: 'decimal', role: 'measure', label_uz: 'Minimal', unit: 'so‘m/t' },
  value_max: { name: 'value_max', type: 'decimal', role: 'measure', label_uz: 'Maksimal', unit: 'so‘m/t' },
} as const

function table(cols: (keyof typeof COLS)[], rows: unknown[][]): ResultTable {
  return { name: 'series', title_uz: 'Qator', columns: cols.map((c) => COLS[c]), rows, row_count: rows.length } as ResultTable
}

function descriptor(ys: string[], annotations?: ChartDescriptor['annotations']): ChartDescriptor {
  return {
    protocol_version: 'chart.v1', chart_type: 'line', title: 't', query_result_id: 'q', table: 'series',
    x_axis: { column: 'period', label: 'Sana', scale: 'time' },
    y_axes: [{ column: ys[0], label: 'Narx', zero_based: false }],
    series: ys.map((y, i) => ({ y_column: y, label: y, kind: 'line', role: i === 0 ? 'primary' : 'group' })),
    annotations,
  } as unknown as ChartDescriptor
}

function host() {
  const chart = echarts.init(null, undefined, { renderer: 'svg', ssr: true, width: 400, height: 240 })
  const set = (d: ChartDescriptor, t: ResultTable) =>
    chart.setOption(buildOption(d, t, theme, baseOption(theme, true, 400)) as never, { replaceMerge: [...REPLACE_MERGE], lazyUpdate: false })
  const state = () => chart.getOption() as { series: { id: string; name: string; markLine?: { data: unknown[] } }[]; yAxis: unknown[]; legend: { show: boolean }[]; dataZoom: unknown[] }
  return { chart, set, state }
}

const RANGE = table(['period', 'value_min', 'value_max'], [['2024-01-02', '1', '2'], ['2024-01-03', '2', '3']])
const SINGLE = table(['period', 'value'], [['2024-01-02', '5'], ['2024-01-03', '6']])

describe('chart updates', () => {
  it('removes lines an update no longer has and keeps the ones it still has', () => {
    const { chart, set, state } = host()
    set(descriptor(['value_min', 'value_max']), RANGE)
    expect(state().series.map((s) => s.id)).toEqual(['value_min:value_min', 'value_max:value_max'])
    expect(state().legend[0].show).toBe(true)
    set(descriptor(['value']), SINGLE)
    expect(state().series.map((s) => s.id)).toEqual(['value:value'])
    expect(state().legend[0].show).toBe(false)
    // Back to two lines: the legend shows again (merge mode kept show: false).
    set(descriptor(['value_min', 'value_max']), RANGE)
    expect(state().series.map((s) => s.name)).toEqual(['value_min', 'value_max'])
    expect(state().legend[0].show).toBe(true)
    chart.dispose()
  })

  it('clears annotations and data zoom an update no longer has', () => {
    const { chart, set, state } = host()
    const long = table(['period', 'value'], Array.from({ length: 70 }, (_, i) => [`2024-03-${String((i % 28) + 1).padStart(2, '0')}`, String(i)]))
    set(descriptor(['value'], [{ kind: 'vline', x: '2024-03-05', label: 'Epizod' }] as ChartDescriptor['annotations']), long)
    expect(state().series[0].markLine?.data).toHaveLength(1)
    expect(state().dataZoom).toHaveLength(2)
    set(descriptor(['value']), SINGLE)
    expect(state().series[0].markLine?.data ?? []).toHaveLength(0)
    expect(state().dataZoom).toHaveLength(0)
    expect(state().yAxis).toHaveLength(1)
    chart.dispose()
  })
})
