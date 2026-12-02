import { describe, expect, it } from 'vitest'
import { computeLayout, panelHeights } from '../engine/panels'
import { SAMPLE_PANELS } from '../timeline'

// Representative emblem aspect (width / height) from the contour data; the layout must hold for
// anything close to it.
const ASPECT = 0.983
// Matches the engine's compact query: (max-width: 720px).
const isCompact = (w: number) => w <= 720

const VIEWPORTS: [number, number][] = [
  [1920, 1080],
  [1440, 900],
  [1366, 768],
  [1280, 800],
  [1024, 768],
  [768, 1024],
  [844, 390],
  [640, 360],
  [390, 844],
  [375, 667],
  [320, 568],
]

describe('computeLayout', () => {
  it.each(VIEWPORTS)('keeps panels on screen and clear of the emblem at %ix%i', (w, h) => {
    const compact = isCompact(w)
    const { layout, emblemPx, liftPx } = computeLayout(w, h, compact, ASPECT, true)
    const emblemW = emblemPx * ASPECT
    expect(emblemPx).toBeGreaterThan(0)
    expect(emblemW).toBeLessThanOrEqual(w)

    if (layout.mode === 'side') {
      const emblemLeft = (w - emblemW) / 2
      const emblemRight = (w + emblemW) / 2
      for (const r of [layout.left, layout.right]) {
        expect(r.x).toBeGreaterThanOrEqual(0)
        expect(r.x + r.w).toBeLessThanOrEqual(w)
        expect(r.y).toBeGreaterThanOrEqual(0)
        expect(r.y + r.h).toBeLessThanOrEqual(h)
        // Wide enough for the longest ledger / card lines without collisions.
        expect(r.w).toBeGreaterThanOrEqual(240)
      }
      expect(layout.left.x + layout.left.w).toBeLessThanOrEqual(emblemLeft)
      expect(layout.right.x).toBeGreaterThanOrEqual(emblemRight)
      expect(liftPx).toBe(0)
    } else if (layout.mode === 'dock') {
      const d = layout.dock
      const emblemBottom = h / 2 - liftPx + emblemPx / 2
      const tallest = Math.max(...Object.values(panelHeights(compact)))
      expect(d.y).toBeGreaterThanOrEqual(emblemBottom)
      expect(d.h).toBeGreaterThanOrEqual(tallest)
      // Clear of the bottom HUD row and the skip button.
      expect(d.y + d.h).toBeLessThanOrEqual(h - (compact ? 64 : 84))
      expect(d.x).toBeGreaterThanOrEqual(0)
      expect(d.x + d.w).toBeLessThanOrEqual(w)
      // The emblem stays a readable size above the panels.
      expect(emblemPx).toBeGreaterThanOrEqual(h * 0.3)
    } else {
      expect(liftPx).toBe(0)
    }
  })

  it('picks the expected mode for the target viewports', () => {
    const mode = (w: number, h: number) => computeLayout(w, h, isCompact(w), ASPECT, true).layout.mode
    expect(mode(1920, 1080)).toBe('side')
    expect(mode(1440, 900)).toBe('side')
    expect(mode(1024, 768)).toBe('dock')
    expect(mode(768, 1024)).toBe('dock')
    expect(mode(390, 844)).toBe('dock')
    expect(mode(320, 568)).toBe('dock')
    // Landscape phones: too short for a panel under the emblem.
    expect(mode(844, 390)).toBe('none')
    expect(mode(640, 360)).toBe('none')
  })

  it('only side mode has a ledger-to-cluster trace anchor', () => {
    expect(computeLayout(1440, 900, false, ASPECT, true).layout.flaggedRowsY).not.toBeNull()
    expect(computeLayout(390, 844, true, ASPECT, true).layout.flaggedRowsY).toBeNull()
  })

  it.each(VIEWPORTS)('with the sample hidden (the default) centres the emblem at %ix%i, nothing reserved', (w, h) => {
    expect(SAMPLE_PANELS).toBe(0)
    const compact = isCompact(w)
    const plan = computeLayout(w, h, compact, ASPECT)
    expect(plan.layout.mode).toBe('none')
    expect(plan.liftPx).toBe(0)
    expect(plan.layout.flaggedRowsY).toBeNull()
    expect(plan.emblemPx * ASPECT).toBeLessThanOrEqual(w)
    expect(plan.emblemPx).toBeLessThanOrEqual(h)
    // Never smaller than with the panels, and on wide screens exactly the size it had beside them.
    const withPanels = computeLayout(w, h, compact, ASPECT, true)
    expect(plan.emblemPx).toBeGreaterThanOrEqual(withPanels.emblemPx)
    if (withPanels.layout.mode === 'side') expect(plan.emblemPx).toBe(withPanels.emblemPx)
  })
})
