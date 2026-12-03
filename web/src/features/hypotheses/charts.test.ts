import { describe, expect, it } from 'vitest'
import type { ChartTheme } from '../../charts/theme'
import { buildMovementComparison, buildObservedSeries, buildSimulatedPaths, buildWaterfall, timeLabel, waterfallSteps, type ObservedPoint } from './charts'

const theme: ChartTheme = {
  font: 'Onest', text: '#111', textMuted: '#666', grid: '#eee', axis: '#ccc', crosshair: '#999', background: '#fff',
  tooltipBg: '#fff', tooltipText: '#111', tooltipBorder: '#ccc', categorical: ['#002c7d'],
  roles: { primary: '#002c7d', group: '#d55e00', control: '#6b7280', benchmark: '#009e73', muted: '#c9ced6' },
  up: '#00874f', down: '#d12c3a', critical: '#c8102e', warning: '#f2a531', sequential: ['#ebeff7', '#002c7d'],
}

const observed: ObservedPoint[] = [
  { date: '2026-11-02', value: 100, observation_id: 'o1' },
  { date: '2026-11-04', value: 112, observation_id: 'o3' },
]

type Series = { id: string; type: string; data: unknown[]; lineStyle?: { type?: string }; xAxisIndex?: number; markLine?: { data: unknown[] }; markArea?: { data: unknown[] } }

describe('observed series', () => {
  it('draws only the observed prices, with the event window and markers; no expected line exists to draw', () => {
    const option = buildObservedSeries(
      { observed, markers: [{ date: '2026-11-04', kind: 'end', label: 'Oxiri' }], window: { start: '2026-11-03', end: '2026-11-04' }, unit: 'so‘m/kg', factor: null },
      theme,
      {},
    ) as { series: Series[]; grid: unknown[] }
    expect(option.series.map((s) => s.id)).toEqual(['observed'])
    expect(option.series[0].lineStyle?.type).toBeUndefined()
    expect(option.series[0].markLine?.data).toEqual([{ name: 'Oxiri', xAxis: '2026-11-04' }])
    expect(option.series[0].markArea?.data).toHaveLength(1)
    expect(option.grid).toHaveLength(1)
  })

  it('draws an expected path dashed with its band stacked as low plus height, and leaves gaps where values are null', () => {
    const option = buildObservedSeries(
      {
        observed: [...observed, { date: '2026-11-05', value: null, observation_id: null }],
        markers: [],
        window: null,
        unit: 'so‘m/kg',
        factor: null,
        expectedPath: [
          { date: '2026-11-02', value: 100, low: 98, high: 103 },
          { date: '2026-11-04', value: 101, low: null, high: null },
          { date: '2026-11-05', value: null, low: null, high: null },
        ],
      },
      theme,
      {},
    ) as { series: (Series & { connectNulls?: boolean; stack?: string })[]; legend: { data: string[] } }
    expect(option.series.map((s) => s.id)).toEqual(['expected-band-base', 'expected-band', 'expected', 'observed'])
    const [base, band, expected, obs] = option.series
    expect(base.data).toEqual([['2026-11-02', 98], ['2026-11-04', null], ['2026-11-05', null]])
    expect(band.data).toEqual([['2026-11-02', 5], ['2026-11-04', null], ['2026-11-05', null]])
    expect(base.stack).toBe(band.stack)
    expect(expected.lineStyle?.type).toBe('dashed')
    expect(expected.data).toEqual([['2026-11-02', 100], ['2026-11-04', 101], ['2026-11-05', null]])
    expect(obs.lineStyle?.type).toBeUndefined()
    expect(obs.data.at(-1)).toEqual(['2026-11-05', null])
    expect(option.series.every((s) => s.connectNulls === false)).toBe(true)
    expect(option.legend.data).toEqual(['Kuzatilgan narx', 'Kutilgan', 'Kutilgan oraliq'])
  })

  it('puts a factor on its own grid and axis with its unit, never on the price scale', () => {
    const option = buildObservedSeries(
      { observed, markers: [], window: null, unit: 'so‘m/kg', factor: { label: 'USD/UZS', unit: 'so‘m', points: [{ date: '2026-11-02', value: 12900 }] } },
      theme,
      {},
    ) as { series: Series[]; grid: unknown[]; yAxis: { id: string; name: string }[] }
    const factor = option.series.find((s) => s.id === 'factor')
    expect(factor?.xAxisIndex).toBe(1)
    expect(option.grid).toHaveLength(2)
    expect(option.yAxis.map((a) => [a.id, a.name])).toEqual([
      ['y:price', 'so‘m/kg'],
      ['y:factor', 'so‘m'],
    ])
  })
})

describe('simulated paths', () => {
  it('draws the server’s paths as sent, the baseline dashed and a band only from the server’s bounds', () => {
    const option = buildSimulatedPaths(
      [
        { id: 'b', label: 'Bazaviy', role: 'baseline', points: [[0, 0], [30, 1]] },
        { id: 's', label: 'cost_shock', role: 'scenario', points: [[0, 0], [30, 9]], low: [0, 7], high: [0, 11] },
      ],
      theme,
      {},
    ) as { series: { id: string; data: number[][]; lineStyle?: { type?: string } }[] }
    const byId = new Map(option.series.map((s) => [s.id, s]))
    expect(byId.get('b')?.lineStyle?.type).toBe('dashed')
    expect(byId.get('s')?.data).toEqual([[0, 0], [30, 9]])
    expect(byId.get('s:band-base')?.data).toEqual([[0, 0], [30, 7]])
    expect(byId.get('s:band')?.data).toEqual([[0, 0], [30, 4]])
    expect(byId.has('b:band')).toBe(false)
  })
})

describe('simulated paths over dates', () => {
  it('uses a time axis with the given unit, keeps null values as gaps and draws the band only where both bounds exist', () => {
    const option = buildSimulatedPaths(
      [{ id: 's', label: 'Stsenariy', role: 'scenario', points: [['2026-01-05', 0], ['2026-01-12', null], ['2026-01-19', 4]], low: [0, null, 2], high: [0, null, 7] }],
      theme,
      {},
      { x: 'date', unit: '% (bazaviy davrdan)', suffix: ' %' },
    ) as { xAxis: { type: string }; yAxis: { name: string }; series: { id: string; data: unknown[]; connectNulls?: boolean }[] }
    expect(option.xAxis.type).toBe('time')
    expect(option.yAxis.name).toBe('% (bazaviy davrdan)')
    const byId = new Map(option.series.map((s) => [s.id, s]))
    expect(byId.get('s')?.data).toEqual([['2026-01-05', 0], ['2026-01-12', null], ['2026-01-19', 4]])
    expect(byId.get('s:band-base')?.data).toEqual([['2026-01-05', 0], ['2026-01-12', null], ['2026-01-19', 2]])
    expect(byId.get('s:band')?.data).toEqual([['2026-01-05', 0], ['2026-01-12', null], ['2026-01-19', 5]])
    expect(option.series.every((s) => s.connectNulls === false)).toBe(true)
  })
})

describe('time axis labels', () => {
  it('read back the local date ECharts parsed, whatever the browser time zone', () => {
    // ECharts turns '2026-11-03' into local midnight; east of UTC that instant is still 2 November in UTC.
    expect(timeLabel(new Date(2026, 10, 3).getTime())).toBe('03.11.2026')
    expect(timeLabel(new Date(2026, 0, 1).getTime())).toBe('01.01.2026')
  })
})

describe('observed against expected change', () => {
  it('draws the prediction interval as a floating bar from its lower bound, with expected and observed points', () => {
    const option = buildMovementComparison({ observed_pct: 9.5, expected_pct: 2.1, low_pct: -1.5, high_pct: 5.8, level: 0.95, residual_pct: 7.2 }, theme, {}) as {
      series: { id: string; data: unknown[]; stackStrategy?: string }[]
    }
    const byId = Object.fromEntries(option.series.map((s) => [s.id, s]))
    expect(byId['interval-base'].data).toEqual([-1.5, null])
    expect((byId['interval'].data[0] as number).toFixed(1)).toBe('7.3')
    expect(byId['interval-base'].stackStrategy).toBe('all')
    expect(byId['points'].data).toEqual([
      expect.objectContaining({ value: [2.1, 'Kutilgan'] }),
      expect.objectContaining({ value: [9.5, 'Kuzatilgan'] }),
    ])
  })
})

describe('factor waterfall', () => {
  const d = {
    total_log_points: 12,
    total_pct: 12.75,
    unexplained_log_points: 2,
    unexplained_pct: 2.02,
    contributions: [
      { factor: 'wholesale_price', label: 'Ulgurji narx', log_points: 15, pct: 16.18 },
      { factor: 'usd_uzs', label: 'Valyuta kursi', log_points: -5, pct: -4.88 },
    ],
  }

  it('floats each factor from the running total, then the unexplained part, then the total from zero', () => {
    expect(waterfallSteps(d).map(({ label, base, height, value, kind }) => ({ label, base, height, value, kind }))).toEqual([
      { label: 'Ulgurji narx', base: 0, height: 15, value: 15, kind: 'factor' },
      { label: 'Valyuta kursi', base: 10, height: 5, value: -5, kind: 'factor' },
      { label: 'Tushuntirilmagan qism', base: 10, height: 2, value: 2, kind: 'unexplained' },
      { label: 'Kuzatilgan o‘zgarish', base: 0, height: 12, value: 12, kind: 'total' },
    ])
  })

  it('floats steps that cross zero from their lower end', () => {
    const steps = waterfallSteps({
      total_log_points: -30,
      total_pct: -25.9,
      unexplained_log_points: 0,
      unexplained_pct: 0,
      contributions: [
        { factor: 'a', label: 'A', log_points: 20, pct: null },
        { factor: 'b', label: 'B', log_points: -50, pct: null },
      ],
    })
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
