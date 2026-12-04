import { describe, expect, it } from 'vitest'
import { regionsResult } from '../fixtures.test-helpers'
import { parseRegionRows } from '../model'
import { MAX_DATA_HEIGHT_M, regions3D } from './regions3d'
import { changeStep } from './scales'

describe('regions3D', () => {
  it('extrudes |change| on the series bound, linearly from zero above the slab, never below it', () => {
    // On the published basis (so‘m/kg), as the live dataset gives it.
    const rows = parseRegionRows(regionsResult({ published: true })).rows
    const { regions, bound, boundSource } = regions3D(rows, 1.8)
    expect(bound).toBe(1.8)
    expect(boundSource).toBe('series')
    expect(regions.size).toBe(14)
    const all = [...regions.values()]
    expect(all.every((r) => r.height >= 0 && r.height <= MAX_DATA_HEIGHT_M)).toBe(true)
    const tashkent = regions.get('1726')!
    const pct = rows.find((r) => r.soato === '1726')!.changePct!
    expect(tashkent.height).toBeCloseTo((Math.abs(pct) / 1.8) * MAX_DATA_HEIGHT_M, 6)
    expect(tashkent.sign).toBe('up')
    expect(tashkent.step).toBe(changeStep(pct, 1.8))
    expect(tashkent.changeText).toBe('+0,68%')
    expect(tashkent.amountText).toBe('+83 so‘m/kg')
    expect(tashkent.valueText).toMatch(/so‘m/)
    // Only Toshkent shahri rose in this week; every fall has a negative class.
    expect(all.filter((r) => r.sign === 'up')).toHaveLength(1)
    expect(all.filter((r) => r.sign === 'down').every((r) => (r.step ?? 0) < 0)).toBe(true)
  })

  it('falls back to the shown week’s largest |change| and says where the bound comes from', () => {
    const rows = parseRegionRows(regionsResult()).rows
    const { regions, bound, boundSource } = regions3D(rows, null)
    const largest = Math.max(...rows.map((r) => Math.abs(r.changePct ?? 0)))
    expect(bound).toBe(largest)
    expect(boundSource).toBe('week')
    expect(Math.max(...[...regions.values()].map((r) => r.height))).toBe(MAX_DATA_HEIGHT_M)
  })

  it('gives no height and no class where there is no change: the first observed week', () => {
    const { regions, bound } = regions3D(parseRegionRows(regionsResult({ period: '2026-11-16' })).rows, 1.8)
    expect(bound).toBe(1.8)
    expect([...regions.values()].every((r) => r.height === 0 && r.step === null && r.sign === 'none' && r.changeText === null)).toBe(true)
  })
})
