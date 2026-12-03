/**
 * Pins the user's order of 2026-12-04 00:25 («yashirin qolmasin», decision 72): /cheklar and /chakana are ready, so
 * production lists them in the «Ma’lumot» navigation group, and both routes stay registered.
 */
import { describe, expect, it } from 'vitest'
import { AREA_READY } from '../registry'
import { NAV, isListed, isReady } from '../../workspace/nav'
import { fiscalRoutes, ready } from './routes'

const SHOWN = ['/cheklar', '/chakana']

describe('fiscal and retail readiness in the final', () => {
  it('is ready, so production navigation lists both areas', () => {
    expect(ready).toBe(true)
    for (const to of SHOWN) expect(AREA_READY[to]).toBe(true)
    const items = NAV.flatMap((g) => g.items).filter((item) => SHOWN.includes(item.to))
    expect(items.map((item) => [item.to, isReady(item), isListed(item)])).toEqual([
      ['/cheklar', true, true],
      ['/chakana', true, true],
    ])
  })

  it('lists both in the «Ma’lumot» group under their own names and permissions', () => {
    const group = NAV.find((g) => g.items.some((item) => item.to === '/cheklar'))
    expect(group?.label).toBe('Ma’lumot')
    expect(group?.items.filter((item) => SHOWN.includes(item.to))).toEqual([
      expect.objectContaining({ to: '/cheklar', label: 'Fiskal cheklar', permission: 'fiscal.read' }),
      expect.objectContaining({ to: '/chakana', label: 'Chakana narxlar', permission: 'market.read' }),
    ])
  })

  it('keeps both routes registered', () => {
    expect(fiscalRoutes.map((r) => r.path)).toEqual(['cheklar', 'chakana'])
  })
})
