import { describe, expect, it } from 'vitest'
import type { ChartTheme } from '../../charts/theme'
import { buildObservedExpected, buildWaterfall, residuals, waterfallSteps, type ExpectedSeries, type ObservedPoint } from './charts'

const theme: ChartTheme = {
  font: 'Onest', text: '#111', textMuted: '#666', grid: '#eee', axis: '#ccc', crosshair: '#999', background: '#fff',
  tooltipBg: '#fff', tooltipText: '#111', tooltipBorder: '#ccc', categorical: ['#002c7d'],
  roles: { primary: '#002c7d', group: '#d55e00', control: '#6b7280', benchmark: '#009e73', muted: '#c9ced6' },
  up: '#00874f', down: '#d12c3a', critical: '#c8102e', warning: '#f2a531', sequential: ['#ebeff7', '#002c7d'],
}

const observed: ObservedPoint[] = [
  { date: '2026-11-02', value: 100, observation_id: 'o1' },
  { date: '2026-11-03', value: null, observation_id: null },
  { date: '2026-11-04', value: 112, observation_id: 'o3' },
]

const expected: ExpectedSeries = {
  level: 0.9,
  model: 'baseline@1.0.0',
  points: [
    { date: '2026-11-02', value: 101, lower: 96, upper: 106 },
    { date: '2026-11-03', value: 102, lower: 97, upper: 107 },
    { date: '2026-11-04', value: 103, lower: 98, upper: 108 },
  ],
}

type Series = { id: string; type: string; stack?: string; data: unknown[]; lineStyle?: { type?: string }; xAxisIndex?: number }

describe('observed against expected', () => {
  it('draws observed only when no model was fitted: no expected line, band or residual', () => {
    const option = buildObservedExpected({ observed, expected: null, markers: [], window: null, unit: 'so‘m/kg' }, theme, {}) as {
      series: Series[]
      grid: unknown[]
      legend: { data: string[] }
    }
    expect(option.series.map((s) => s.id)).toEqual(['observed'])
    expect(option.grid).toHaveLength(1)
    expect(option.legend.data).toEqual(['Kuzatilgan narx'])
  })

  it('draws expected dashed with its interval as a stacked band, observed solid, and the residual on its own axis', () => {
    const option = buildObservedExpected(
      { observed, expected, markers: [{ date: '2026-11-04', label: 'O‘sish' }], window: { start: '2026-11-03', end: '2026-11-04' }, unit: 'so‘m/kg' },
      theme,
      {},
    ) as { series: Series[]; grid: unknown[]; yAxis: { id: string }[] }
    const ids = option.series.map((s) => s.id)
    expect(ids).toEqual(['interval-lower', 'interval-width', 'expected', 'observed', 'residual'])
    const byId = Object.fromEntries(option.series.map((s) => [s.id, s]))
    expect(byId['expected'].lineStyle?.type).toBe('dashed')
    expect(byId['observed'].lineStyle?.type).toBeUndefined()
    // The band's visible part is the interval width stacked on the lower edge.
    expect(byId['interval-lower'].data).toEqual([['2026-11-02', 96], ['2026-11-03', 97], ['2026-11-04', 98]])
    expect(byId['interval-width'].data).toEqual([['2026-11-02', 10], ['2026-11-03', 10], ['2026-11-04', 10]])
    expect(byId['interval-lower'].stack).toBe(byId['interval-width'].stack)
    // A missing observation stays a gap, never interpolated.
    expect(byId['observed'].data[1]).toEqual(['2026-11-03', null])
    // The residual has its own grid and axis: never on the price scale.
    expect(byId['residual'].xAxisIndex).toBe(1)
    expect(option.grid).toHaveLength(2)
    expect(option.yAxis.map((a) => a.id)).toEqual(['y:price', 'y:residual'])
  })

  it('prints the true interval bounds in the tooltip, not the band helper values', () => {
    const option = buildObservedExpected({ observed, expected, markers: [], window: null, unit: 'so‘m/kg' }, theme, { tooltip: {} }) as {
      tooltip: { formatter: (p: unknown[]) => string }
    }
    const text = option.tooltip.formatter([
      { seriesId: 'observed', value: ['2026-11-04', 112] },
      { seriesId: 'residual', value: ['2026-11-04', 9] },
    ])
    expect(text).toContain('Kuzatilgan: 112')
    expect(text).toContain('Kutilgan: 103')
    expect(text).toMatch(/Oraliq \(90 %\): 98(,00)? – 108/)
    expect(text).toContain('Qoldiq: 9')
  })

  it('computes residuals only where both an observation and an expectation exist', () => {
    expect(residuals(observed, expected)).toEqual([
      ['2026-11-02', -1],
      ['2026-11-04', 9],
    ])
    expect(residuals(observed, null)).toEqual([])
  })
})

describe('factor waterfall', () => {
  const d = {
    total: 12,
    unit: 'so‘m/kg',
    unexplained: 2,
    contributions: [
      { factor: 'wholesale', label: 'Ulgurji narx', value: 15, lower: 10, upper: 20 },
      { factor: 'fx', label: 'Valyuta kursi', value: -5, lower: -8, upper: -2 },
    ],
  }

  it('floats each factor from the running total, then the unexplained remainder, then the total from zero', () => {
    expect(waterfallSteps(d)).toEqual([
      { label: 'Ulgurji narx', base: 0, height: 15, value: 15, kind: 'factor' },
      { label: 'Valyuta kursi', base: 10, height: 5, value: -5, kind: 'factor' },
      { label: 'Tushuntirilmagan', base: 10, height: 2, value: 2, kind: 'unexplained' },
      { label: 'Jami o‘zgarish', base: 0, height: 12, value: 12, kind: 'total' },
    ])
  })

  it('floats steps that cross zero from their lower end', () => {
    const steps = waterfallSteps({ total: -30, unit: 'x', unexplained: 0, contributions: [{ factor: 'a', label: 'A', value: 20, lower: null, upper: null }, { factor: 'b', label: 'B', value: -50, lower: null, upper: null }] })
    expect(steps[1]).toMatchObject({ base: -30, height: 50 })
    expect(steps[3]).toMatchObject({ base: -30, height: 30, kind: 'total' })
  })

  it('stacks bases and steps regardless of sign', () => {
    const option = buildWaterfall(d, theme, {}) as { series: { id: string; stackStrategy?: string }[] }
    expect(option.series.map((s) => [s.id, s.stackStrategy])).toEqual([
      ['base', 'all'],
      ['step', 'all'],
    ])
  })
})
