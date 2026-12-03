import { describe, expect, it } from 'vitest'
import { availableKinds, availableRanges, cleanPoints, cleanRange, snapDate, snapSpan, visiblePeriod, type PriceSeries } from './model'

const days = (from: string, n: number, step = 1) =>
  Array.from({ length: n }, (_, i) => new Date(Date.parse(`${from}T00:00:00Z`) + i * step * 86_400_000).toISOString().slice(0, 10))
const series = (dates: string[]): PriceSeries[] => [{ id: 'p', label: 'Narx', points: dates.map((time, i) => ({ time, value: 100 + i })) }]

describe('PriceChart model', () => {
  it('sorts points, keeps one per date (the last given) and drops bad dates and non-finite values, keeping gaps', () => {
    expect(
      cleanPoints([
        { time: '2026-11-03', value: 3 },
        { time: '2026-11-01', value: 1 },
        { time: '2026-11-03', value: 4 },
        { time: '2026-11-02', value: null },
        { time: '03.11.2026', value: 5 },
        { time: '2026-11-04', value: Number.NaN },
      ]),
    ).toEqual([
      { time: '2026-11-01', value: 1 },
      { time: '2026-11-02', value: null },
      { time: '2026-11-03', value: 4 },
    ])
    expect(cleanRange([{ time: '2026-11-01', min: 5, max: 3 }, { time: '2026-11-02', min: 1, max: 2 }])).toEqual([{ time: '2026-11-02', min: 1, max: 2 }])
  })

  it('offers an interval only when two observations fall inside it and it shows less than everything', () => {
    // Weekly observations over about five months.
    const weekly = series(days('2026-06-29', 22, 7))
    // A week holds the latest two weekly figures (one week-on-week step); six months would show everything.
    expect(availableRanges(weekly)).toEqual(['1W', '1M', '3M', 'ALL'])
    // Monthly figures: a month holds the latest two (month-on-month); three months would show everything.
    expect(availableRanges(series(['2026-01-01', '2026-02-01', '2026-03-01', '2026-04-01']))).toEqual(['1M', 'ALL'])
    expect(availableRanges(series(['2026-01-01', '2026-02-01', '2026-03-15']))).toEqual(['3M', 'ALL'].slice(1))
    expect(availableRanges([])).toEqual([])
  })

  it('shows an explicit period clamped to the data, else the interval back from the latest observation', () => {
    const daily = series(days('2026-01-01', 200))
    expect(visiblePeriod(daily, '1M')).toEqual({ from: '2026-06-18', to: '2026-07-19' })
    expect(visiblePeriod(daily, 'ALL')).toEqual({ from: '2026-01-01', to: '2026-07-19' })
    expect(visiblePeriod(daily, '1M', '2025-12-01', '2026-02-01')).toEqual({ from: '2026-01-01', to: '2026-02-01' })
    expect(visiblePeriod([], '1M')).toBeNull()
  })

  it('snaps spans and dates to the chart’s dates', () => {
    const dates = ['2026-11-02', '2026-11-09', '2026-11-16']
    expect(snapSpan(dates, '2026-11-03', '2026-11-16')).toEqual({ from: '2026-11-09', to: '2026-11-16' })
    expect(snapSpan(dates, '2026-11-03', '2026-11-05')).toBeNull()
    expect(snapDate(dates, '2026-11-12')).toBe('2026-11-09')
    expect(snapDate(dates, '2026-11-13')).toBe('2026-11-16')
  })

  it('offers the min-max band only with reported minima and maxima', () => {
    expect(availableKinds(false)).not.toContain('range')
    expect(availableKinds(true)).toContain('range')
  })
})
