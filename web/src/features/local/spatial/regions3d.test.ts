import { describe, expect, it } from 'vitest'
import { regionsResult } from '../fixtures.test-helpers'
import { parseRegionRows } from '../model'
import { MAX_HEIGHT_M, regions3D } from './regions3d'

describe('regions3D', () => {
  it('extrudes |change| linearly from zero, never below it, and colours by the sign', () => {
    const rows = parseRegionRows(regionsResult()).rows
    const { regions, maxAbs } = regions3D(rows)
    expect(regions.size).toBe(14)
    const all = [...regions.values()]
    expect(all.every((r) => r.height >= 0)).toBe(true)
    expect(Math.max(...all.map((r) => r.height))).toBe(MAX_HEIGHT_M)
    // Toshkent shahri is the only rise in this week; the rest fell.
    expect(regions.get('1726')?.sign).toBe('up')
    expect(all.filter((r) => r.sign === 'up')).toHaveLength(1)
    const tashkent = regions.get('1726')!
    const pct = rows.find((r) => r.soato === '1726')!.changePct!
    expect(tashkent.height).toBeCloseTo((pct / maxAbs) * MAX_HEIGHT_M, 6)
    expect(tashkent.changeText).toBe('+0,68%')
    expect(tashkent.valueText).toMatch(/so‘m/)
  })

  it('gives no height and no sign where there is no change: the first observed week', () => {
    const { regions, maxAbs } = regions3D(parseRegionRows(regionsResult({ period: '2026-11-16' })).rows)
    expect(maxAbs).toBe(0)
    expect([...regions.values()].every((r) => r.height === 0 && r.sign === 'none' && r.changeText === null)).toBe(true)
  })
})
