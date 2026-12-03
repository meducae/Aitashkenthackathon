import { describe, expect, it } from 'vitest'
import type { ChartTheme } from '../../charts/theme'
import {
  branchesByLines,
  seriesOption,
  seriesPoints,
  seriesSkus,
  seriesUnit,
  stateBars,
  stateColor,
  statesOption,
  type PricePoint,
} from './charts'
import type { ResultTableData } from './model'

const THEME = {
  text: 'text',
  textMuted: 'muted-text',
  grid: 'grid',
  axis: 'axis',
  categorical: ['c0', 'c1'],
  roles: { primary: 'primary', group: 'group', control: 'control', benchmark: 'benchmark', muted: 'muted' },
  up: 'up',
  down: 'down',
  critical: 'critical',
  warning: 'warning',
} as unknown as ChartTheme

function table(name: string, columns: string[], rows: unknown[][]): ResultTableData {
  return {
    name,
    title_uz: name,
    columns: columns.map((c) => ({ name: c, type: 'string', role: 'dimension', label_uz: c })),
    rows,
    row_count: rows.length,
  } as ResultTableData
}

describe('state bars', () => {
  const byState = table(
    'by_state',
    ['state', 'eligible', 'receipts', 'lines'],
    [
      ['rejected', false, 1, 2],
      ['verified', true, 0, 0],
      ['quarantined', false, 2, 3],
      ['accepted_with_limitations', true, 4, 9],
      ['pending_verification', false, 1, 1],
    ],
  )

  it('keeps states with receipts, in display order, with eligibility from the server', () => {
    expect(stateBars(byState)).toEqual([
      { state: 'accepted_with_limitations', label: 'Cheklov bilan qabul', receipts: 4, eligible: true },
      { state: 'pending_verification', label: 'Tekshiruv kutilmoqda', receipts: 1, eligible: false },
      { state: 'quarantined', label: 'Karantinda', receipts: 2, eligible: false },
      { state: 'rejected', label: 'Rad etilgan', receipts: 1, eligible: false },
    ])
  })

  it('colours bars by role through the chart theme only', () => {
    const colours = stateBars(byState).map((b) => stateColor(b, THEME))
    expect(colours).toEqual(['primary', 'muted', 'warning', 'critical'])
    const option = statesOption(stateBars(byState), THEME, {}) as {
      yAxis: { data: string[] }
      series: { data: { value: number; itemStyle: { color: string } }[] }[]
    }
    expect(option.yAxis.data).toEqual(['Cheklov bilan qabul', 'Tekshiruv kutilmoqda', 'Karantinda', 'Rad etilgan'])
    expect(option.series[0].data.map((d) => [d.value, d.itemStyle.color])).toEqual([
      [4, 'primary'],
      [1, 'muted'],
      [2, 'warning'],
      [1, 'critical'],
    ])
  })
})

describe('price series', () => {
  // Column order differs from the server's on purpose: values are read by name, never by position.
  const daily = table(
    'daily',
    ['price_median', 'obs_date', 'entity_id', 'product_key', 'product_label', 'price_unit', 'lines', 'price_min', 'price_max'],
    [
      [14500, '2026-11-28', 'B-2', 'sugar', 'Shakar', 'so‘m/kg', 1, 14500, 14500],
      [14600, '2026-11-28', 'B-1', 'sugar', 'Shakar', 'so‘m/kg', 3, 14000, 15000],
      [7000, '2026-11-28', 'B-1', 'flour', 'Un', 'so‘m/kg', 1, 7000, 7000],
      [14800, '2026-11-29', 'B-2', 'sugar', 'Shakar', 'so‘m/kg', 2, 14700, 14900],
      [14900, '2026-11-29', 'B-3', 'sugar', 'Shakar', 'so‘m/kg', 3, 14900, 14900],
    ],
  )

  it('lists SKUs in first-seen order with their labels and units', () => {
    expect(seriesSkus(daily)).toEqual([
      ['sugar', 'Shakar'],
      ['flour', 'Un'],
    ])
    expect(seriesUnit(daily, 'flour')).toBe('so‘m/kg')
    expect(seriesUnit(daily, 'salt')).toBe('')
  })

  it('maps one SKU’s rows to points by column name', () => {
    expect(seriesPoints(daily, 'sugar')[1]).toEqual({
      date: '2026-11-28',
      entity: 'B-1',
      min: 14000,
      median: 14600,
      max: 15000,
      lines: 3,
    })
    expect(seriesPoints(daily, 'flour')).toHaveLength(1)
  })

  it('orders branches by receipt lines, ties by code', () => {
    // B-1: 3 lines, B-2: 1 + 2 = 3 lines, B-3: 3 lines: a three-way tie resolved by code.
    expect(branchesByLines(seriesPoints(daily, 'sugar'))).toEqual(['B-1', 'B-2', 'B-3'])
    const points: PricePoint[] = [
      { date: 'd', entity: 'A', min: 1, median: 1, max: 1, lines: 1 },
      { date: 'd', entity: 'Z', min: 1, median: 1, max: 1, lines: 5 },
    ]
    expect(branchesByLines(points)).toEqual(['Z', 'A'])
  })

  it('draws one line per branch with [date, median, min, max, lines] and a tooltip from those values', () => {
    const points = seriesPoints(daily, 'sugar')
    const option = seriesOption(points, ['B-2', 'B-1'], 'so‘m/kg', THEME, { animation: false }) as {
      animation: boolean
      yAxis: { name: string }
      series: { name: string; color: string; data: unknown[][] }[]
      tooltip: { formatter: (p: { seriesName: string; data: unknown[] }) => string }
    }
    expect(option.animation).toBe(false)
    expect(option.yAxis.name).toBe('so‘m/kg')
    expect(option.series.map((s) => [s.name, s.color])).toEqual([
      ['B-2', 'c0'],
      ['B-1', 'c1'],
    ])
    expect(option.series[0].data).toEqual([
      ['2026-11-28', 14500, 14500, 14500, 1],
      ['2026-11-29', 14800, 14700, 14900, 2],
    ])
    const tip = option.tooltip.formatter({ seriesName: 'B-1', data: ['2026-11-28', 14600, 14000, 15000, 3] })
    expect(tip).toContain('B-1')
    expect(tip).toContain('3 satr')
    expect(tip).toMatch(/median 14\D?600,00 · min 14\D?000,00 · max 15\D?000,00 so‘m\/kg/)
  })
})
