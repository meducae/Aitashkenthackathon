import { describe, expect, it } from 'vitest'
import { SAMPLE_ROWS, SAMPLE_SELLERS, SAMPLE_SIGNAL, fmtPct, fmtPp, fmtPrice, lastChange, median } from '../sample'

/** The illustrative sample must satisfy the detector rules described on /metodologiya. */
describe('intro sample', () => {
  const group = SAMPLE_SELLERS.filter((s) => !s.control)

  it('forms a group: at least three owners, each |r| ≥ 3%, same direction, spread ≤ 2 pp', () => {
    expect(group.length).toBeGreaterThanOrEqual(3)
    for (const s of group) expect(Math.abs(lastChange(s))).toBeGreaterThanOrEqual(3)
    expect(new Set(group.map((s) => Math.sign(lastChange(s)))).size).toBe(1)
    expect(SAMPLE_SIGNAL.spread).toBeLessThanOrEqual(2)
  })

  it('enters the review queue: d = group median − control median ≥ 3', () => {
    expect(SAMPLE_SIGNAL.d).toBeCloseTo(SAMPLE_SIGNAL.groupMedian - SAMPLE_SIGNAL.controlMedian, 10)
    expect(SAMPLE_SIGNAL.d).toBeGreaterThanOrEqual(3)
    for (const s of SAMPLE_SELLERS.filter((x) => x.control)) expect(Math.abs(lastChange(s))).toBeLessThan(3)
  })

  it('has one ledger row per owner per day', () => {
    expect(SAMPLE_ROWS).toHaveLength(SAMPLE_SELLERS.length * 2)
    expect(SAMPLE_ROWS.filter((r) => r.signalDay)).toHaveLength(SAMPLE_SELLERS.length)
  })

  it('formats numbers the Uzbek way', () => {
    expect(fmtPrice(13100)).toBe('13 100')
    expect(fmtPct(5.645)).toBe('+5,6%')
    expect(fmtPct(-0.4)).toBe('−0,4%')
    expect(fmtPct(0)).toBe('0,0%')
    expect(fmtPp(5.61)).toBe('5,6 f.p.')
    expect(median([3, 1, 2])).toBe(2)
    expect(median([4, 1, 2, 3])).toBe(2.5)
  })
})
