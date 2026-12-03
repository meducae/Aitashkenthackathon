// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'
import type { ChartDescriptor } from '../api/generated/contracts'
import { labelSlotsFor } from './axisLabels'
import { buildOption, ChartBuildError, formatValue, type TableLike } from './buildOption'
import type { ChartTheme } from './theme'

const theme: ChartTheme = {
  font: 'Onest', text: '#111', textMuted: '#666', grid: '#eee', axis: '#ccc', crosshair: '#999', background: '#fff',
  tooltipBg: '#fff', tooltipText: '#111', tooltipBorder: '#ccc', categorical: ['#002c7d', '#e69f00', '#009e73'],
  roles: { primary: '#002c7d', group: '#d55e00', control: '#6b7280', benchmark: '#009e73', muted: '#c9ced6', scenario: '#6e4fc4' },
  up: '#00874f', down: '#d12c3a', critical: '#c8102e', warning: '#f2a531', sequential: ['#ebeff7', '#002c7d'],
}

const table: TableLike = {
  columns: [
    { name: 'week', type: 'date', role: 'dimension', label_uz: 'Hafta' },
    { name: 'seller', type: 'string', role: 'identifier', label_uz: 'Sotuvchi' },
    { name: 'price_median', type: 'number', role: 'measure', label_uz: 'Mediana narx', unit: 'so‘m/t', currency: 'UZS' },
  ],
  rows: [
    ['2025-01-06', 'A', 1000],
    ['2025-01-13', 'A', 1050],
    ['2025-01-06', 'B', 990],
    ['2025-01-13', 'B', null],
  ],
}

const base: ChartDescriptor = {
  chart_type: 'line',
  title: 'Narx',
  query_result_id: 'r1',
  x_axis: { column: 'week', scale: 'time' },
  y_axes: [{ column: 'price_median' }],
  series: [{ y_column: 'price_median', group_by: 'seller' }],
}

describe('buildOption', () => {
  it('plots exactly the result values, one series per group, gaps kept as null', () => {
    const option = buildOption(base, table, theme, {}) as { series: { name: string; data: unknown[] }[] }
    expect(option.series.map((s) => s.name)).toEqual(['A', 'B'])
    expect(option.series[0].data).toEqual([['2025-01-06', 1000], ['2025-01-13', 1050]])
    expect(option.series[1].data).toEqual([['2025-01-06', 990], ['2025-01-13', null]])
  })

  it('thins date labels to the chart width: three on a 390 px phone, more on a wide panel, never cut at the edges', () => {
    expect(labelSlotsFor(390)).toBe(3)
    expect(labelSlotsFor(352)).toBe(3) // a 22rem inspector at 1440
    expect(labelSlotsFor(1100)).toBe(8)
    expect(labelSlotsFor(0)).toBe(4)
    type Axis = { splitNumber?: number; axisLabel: { hideOverlap: boolean; alignMinLabel: string; alignMaxLabel: string; formatter?: unknown } }
    const phone = (buildOption(base, table, theme, {}, { width: 390, labelSlots: labelSlotsFor(390) }) as { xAxis: Axis }).xAxis
    expect(phone.splitNumber).toBe(3)
    expect(phone.axisLabel).toMatchObject({ hideOverlap: true, alignMinLabel: 'left', alignMaxLabel: 'right' })
    expect(typeof phone.axisLabel.formatter).toBe('function')
    expect((buildOption(base, table, theme, {}, { width: 390, labelSlots: 3 }) as { grid: { right: number } }).grid.right).toBe(36)
    const wide = (buildOption(base, table, theme, {}, { width: 1100, labelSlots: labelSlotsFor(1100) }) as { xAxis: Axis }).xAxis
    expect(wide.splitNumber).toBe(8)
    // A category axis labels every k-th point: 40 weeks on 3 slots label every 14th.
    const many: TableLike = { ...table, rows: Array.from({ length: 40 }, (_, i) => [`W${i}`, 'A', 1000 + i]) }
    const category = { ...base, x_axis: { column: 'week', scale: 'category' as const } }
    const manyTable: TableLike = { ...many, columns: [{ ...table.columns[0], type: 'string' }, table.columns[1], table.columns[2]] }
    const axis = (buildOption(category, manyTable, theme, {}, { width: 390, labelSlots: 3 }) as { xAxis: { axisLabel: { interval: number } } }).xAxis
    expect(axis.axisLabel.interval).toBe(13)
  })

  it('does not force price axes to zero unless asked', () => {
    const option = buildOption(base, table, theme, {}) as { yAxis: { scale: boolean; name: string }[] }
    expect(option.yAxis[0].scale).toBe(true)
    expect(option.yAxis[0].name).toBe('Mediana narx, so‘m/t')
    const zero = buildOption({ ...base, y_axes: [{ column: 'price_median', zero_based: true }] }, table, theme, {}) as { yAxis: { scale: boolean }[] }
    expect(zero.yAxis[0].scale).toBe(false)
  })

  it('rejects descriptors that reference missing columns or absent annotation points', () => {
    expect(() => buildOption({ ...base, series: [{ y_column: 'nope' }] }, table, theme, {})).toThrow(ChartBuildError)
    expect(() =>
      buildOption({ ...base, annotations: [{ kind: 'vline', x: '2030-01-01', label: 'x' }] }, table, theme, {}),
    ).toThrow(ChartBuildError)
  })

  it('places annotations only at x values present in the result', () => {
    const option = buildOption(
      { ...base, annotations: [{ kind: 'point', x: '2025-01-13', y_column: 'price_median', label: 'sakrash', severity: 'notable' }] },
      table, theme, {},
    ) as { series: { markPoint?: { data: { coord: unknown[] }[] } }[] }
    expect(option.series[0].markPoint?.data[0].coord).toEqual(['2025-01-13', 1050])
  })

  it('colours control and benchmark series by role and dashes them', () => {
    const option = buildOption(
      { ...base, series: [{ y_column: 'price_median', role: 'control', label: 'Nazorat' }] },
      { ...table, rows: table.rows.slice(0, 2) }, theme, {},
    ) as { series: { lineStyle: { color: string; type: string } }[] }
    expect(option.series[0].lineStyle).toMatchObject({ color: '#6b7280', type: 'dashed' })
  })

  it('draws a scenario series dashed beside the observed (solid) one', () => {
    const option = buildOption(
      {
        ...base,
        series: [
          { y_column: 'price_median', label: 'Kuzatilgan' },
          { y_column: 'price_median', role: 'scenario', label: 'Ssenariy' },
        ],
      },
      { ...table, rows: table.rows.slice(0, 2) }, theme, {},
    ) as { series: { name: string; lineStyle: { type: string; color?: string }; itemStyle?: { color?: string } }[] }
    const byName = Object.fromEntries(option.series.map((s) => [s.name, s.lineStyle.type]))
    expect(byName).toMatchObject({ Kuzatilgan: 'solid', Ssenariy: 'dashed' })
    // Simulated output always wears the simulation violet, never an observed series' colour.
    const scenario = option.series.find((s) => s.name === 'Ssenariy')!
    expect(scenario.lineStyle.color ?? scenario.itemStyle?.color).toBe('#6e4fc4')
  })

  it('formats values with their unit', () => {
    expect(formatValue(1234567, table.columns[2])).toBe('1 234 567 so‘m/t')
    expect(formatValue('2025-01-06', table.columns[0])).toBe('06.01.2025')
  })

  it('lists only drawn series in the legend, never a band\'s helper series', () => {
    const banded: TableLike = {
      columns: [
        ...table.columns,
        { name: 'lo', type: 'number', role: 'measure', label_uz: 'Quyi' },
        { name: 'hi', type: 'number', role: 'measure', label_uz: 'Yuqori' },
      ],
      rows: table.rows.map((r) => [...r, 900, 1100]),
    }
    const option = buildOption({ ...base, series: [{ y_column: 'price_median', group_by: 'seller', band: ['lo', 'hi'] }] }, banded, theme, {}) as {
      series: { name: string }[]
      legend: { show: boolean; type: string; data: string[] }
    }
    // Two groups, each with a band: six series drawn, two in the legend.
    expect(option.series).toHaveLength(6)
    expect(option.legend).toMatchObject({ show: true, type: 'scroll', data: ['A', 'B'] })
    // The plot starts below the legend line, so the y-axis name never overlaps it.
    expect((option as unknown as { grid: { top: number } }).grid.top).toBe(56)
    const single = buildOption({ ...base, series: [{ y_column: 'price_median' }] }, table, theme, {}) as { grid: { top: number } }
    expect(single.grid.top).toBe(36)
  })

  it('sets a boolean boundaryGap on category axes only', () => {
    const time = buildOption({ ...base, chart_type: 'bar' }, table, theme, {}) as { xAxis: { type: string; boundaryGap?: unknown } }
    expect(time.xAxis.type).toBe('time')
    expect(time.xAxis.boundaryGap).toEqual(['2%', '2%'])
    const line = buildOption(base, table, theme, {}) as { xAxis: { boundaryGap?: unknown } }
    expect('boundaryGap' in line.xAxis).toBe(false)
    const category = buildOption({ ...base, chart_type: 'bar', x_axis: { column: 'seller' } }, table, theme, {}) as { xAxis: { type: string; boundaryGap?: unknown } }
    expect(category.xAxis).toMatchObject({ type: 'category', boundaryGap: true })
  })
})
