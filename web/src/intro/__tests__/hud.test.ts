import { describe, expect, it } from 'vitest'
import { ANCHORS, CLUSTER } from '../anchors'
import { drawHud, type ProjectedAnchor } from '../engine/hud'
import { computeLayout } from '../engine/panels'
import { SAMPLE_SELLERS, fmtPct, fmtPrice, lastChange } from '../sample'
import { DURATION, PHASE, sampleTimeline } from '../timeline'

/** A 2D context that records every text the HUD prints with a visible alpha, and ignores the rest. */
function recorder() {
  const texts: string[] = []
  let fill = ''
  const ctx = new Proxy({} as Record<string | symbol, unknown>, {
    get(target, key) {
      if (key === 'texts') return texts
      if (key === 'fillText') {
        return (text: string) => {
          const alpha = Number(/rgba\([^)]*,\s*([\d.e-]+)\)/.exec(fill)?.[1] ?? 1)
          if (alpha > 0.01) texts.push(text)
        }
      }
      if (key === 'measureText') return (text: string) => ({ width: text.length * 6 })
      if (key in target) return target[key]
      return () => undefined
    },
    set(target, key, value) {
      if (key === 'fillStyle') fill = String(value)
      target[key] = value
      return true
    },
  })
  return { ctx: ctx as unknown as CanvasRenderingContext2D, texts }
}

const W = 1440
const H = 900
// Every anchor facing the camera, placed at its own position on a 640 × 700 emblem box.
const anchors: ProjectedAnchor[] = ANCHORS.map((a) => ({ x: 400 + a.x * 640, y: 100 + a.y * 700, facing: 1 }))
const bounds = { x0: 400, y0: 100, x1: 1040, y1: 800, cx: 720, cy: 450 }

function printed(samplePanels: number, compact = false) {
  const { ctx, texts } = recorder()
  const plan = computeLayout(W, H, compact, 0.95, samplePanels > 0)
  for (let t = 0; t <= DURATION; t += 0.05) {
    drawHud({ ctx, width: W, height: H, dpr: 1, frame: sampleTimeline(t, samplePanels), anchors, bounds, compact, layout: plan.layout, finalOnly: false })
  }
  return texts
}

describe('HUD with the NAMUNA sample hidden (option A, the default)', () => {
  const hidden = printed(0)
  const shown = printed(1)

  it('prints no sample caption, seller names, seller figures or NAMUNA tag', () => {
    for (const text of hidden) {
      expect(text).not.toMatch(/NAMUNA|SOTUVCHI|NAZORAT|MUSTAQIL EGA|SKU-/)
      expect(text).not.toMatch(/\d\s*%/) // a percentage (the glitch noise may print a bare '%')
    }
    // The exact figures the seller labels print, from the sample itself.
    const figures = SAMPLE_SELLERS.flatMap((s) => [fmtPct(lastChange(s)), ...s.prices.map(fmtPrice)])
    for (const text of hidden) for (const figure of figures) expect(text).not.toContain(figure)
    for (const figure of figures.slice(0, 2)) expect(shown.some((t) => t.includes(figure))).toBe(true)
  })

  it('still annotates the emblem: stage labels and observation points', () => {
    expect(hidden.some((t) => t.includes('ANOMALIYA'))).toBe(true)
    expect(hidden.some((t) => /^OBS-\d{4}/.test(t))).toBe(true)
  })

  it('shows all of it again with the sample on, so the flag is the only switch', () => {
    expect(shown.some((t) => t.includes('NAMUNA'))).toBe(true)
    expect(shown.some((t) => t.startsWith('SOTUVCHI'))).toBe(true)
    expect(shown.some((t) => t.includes('MUSTAQIL EGA'))).toBe(true)
  })

  it('labels the flagged anchors as observation points when the sample is hidden', () => {
    const labelled = CLUSTER.map((i) => ANCHORS[i]).filter((a) => a.label)
    expect(labelled.length).toBeGreaterThan(0)
    for (const a of labelled) expect(hidden).toContain(a.code) // the full code, once typed out
  })

  it('draws the cluster at the anomaly without any sample text', () => {
    const { ctx, texts } = recorder()
    const plan = computeLayout(W, H, false, 0.95)
    drawHud({ ctx, width: W, height: H, dpr: 1, frame: sampleTimeline(PHASE.detect + 0.4), anchors, bounds, compact: false, layout: plan.layout, finalOnly: false })
    expect(texts.length).toBeGreaterThan(0)
    expect(texts.filter((t) => /NAMUNA|SOTUVCHI|\d\s*%/.test(t))).toEqual([])
  })
})
