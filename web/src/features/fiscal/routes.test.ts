/**
 * Pins the user's order of 2026-12-04 00:25 («yashirin qolmasin», confirmed «Ko‘rinib qolsin»; decision 72):
 * /cheklar and /chakana are ready, so production lists them, together in one data group of the navigation and never
 * in a core group, and both routes stay registered. The group's name belongs to workspace/nav.ts and is not pinned
 * here, so this holds whichever order the navigation regroup and this change merge in.
 */
import { describe, expect, it } from 'vitest'
import { AREA_READY } from '../registry'
import { NAV, isListed, isReady } from '../../workspace/nav'
import { fiscalRoutes, ready } from './routes'

const SHOWN = ['/cheklar', '/chakana']
/** Core screens of the chain (docs/PRODUCT.md); the group holding the two data screens holds none of them. */
const CORE = ['/monitoring', '/grafik', '/tekshiruvlar', '/ai-analyst']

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

  it('lists both together in one group with no core screen, under their own names and permissions', () => {
    const groups = NAV.filter((g) => g.items.some((item) => SHOWN.includes(item.to)))
    expect(groups).toHaveLength(1)
    const [group] = groups
    expect(group.items.map((item) => item.to).filter((to) => CORE.includes(to))).toEqual([])
    expect(group.items.filter((item) => SHOWN.includes(item.to))).toEqual([
      expect.objectContaining({ to: '/cheklar', label: 'Fiskal cheklar', permission: 'fiscal.read' }),
      expect.objectContaining({ to: '/chakana', label: 'Chakana narxlar', permission: 'market.read' }),
    ])
  })

  it('keeps both routes registered', () => {
    expect(fiscalRoutes.map((r) => r.path)).toEqual(['cheklar', 'chakana'])
  })
})
