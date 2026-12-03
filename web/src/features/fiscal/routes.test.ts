/**
 * Pins the final-round decision (docs/PRODUCT.md, 2026-12-03 22:35): /cheklar and /chakana are hidden from production
 * navigation and from homeFor, while both routes stay registered and reachable by URL.
 */
import { describe, expect, it } from 'vitest'
import { AREA_READY } from '../registry'
import { NAV, isReady } from '../../workspace/nav'
import { fiscalRoutes, ready } from './routes'

const HIDDEN = ['/cheklar', '/chakana']

describe('fiscal and retail readiness in the final', () => {
  it('is not ready, so production navigation lists neither area', () => {
    expect(ready).toBe(false)
    for (const to of HIDDEN) expect(AREA_READY[to]).toBe(false)
    const items = NAV.flatMap((g) => g.items).filter((item) => HIDDEN.includes(item.to))
    expect(items.map((item) => isReady(item))).toEqual([false, false])
  })

  it('keeps both routes reachable by URL', () => {
    expect(fiscalRoutes.map((r) => r.path)).toEqual(['cheklar', 'chakana'])
  })
})
