import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import contour from '../intro/engine/emblem-contour.json'
import { computeLayout } from '../intro/engine/panels'

// The intro page sizes the emblem's slot in CSS (container units of the stage). These figures must be the engine's own:
// computeLayout's centred emblem with the sample hidden. Otherwise the closing travel would move or scale the emblem.
const css = readFileSync(fileURLToPath(new URL('./IntroPage.module.css', import.meta.url)), 'utf8')
const formulas = [...css.matchAll(/min\((\d+)cqh, (\d+)cqw \/ ([\d.]+)\)/g)].map((m) => m.slice(1).map(Number))
const aspects = [...css.matchAll(/aspect-ratio: ([\d.]+);/g)].map((m) => Number(m[1]))

describe('intro page slot', () => {
  it('has one formula for wide stages and one for compact ones (max-width 720px, as the engine)', () => {
    expect(formulas).toHaveLength(2)
    expect(css).toContain('@media (max-width: 720px)')
  })

  it.each([
    [1440, 900, false],
    [1920, 1080, false],
    [768, 1024, false],
    [1024, 600, false],
    [390, 844, true],
    [720, 400, true],
  ])('matches the engine at %ix%i', (width, height, compact) => {
    const [hShare, wShare, aspect] = formulas[compact ? 1 : 0]
    const slotPx = Math.min((height * hShare) / 100, (width * wShare) / 100 / aspect)
    const engine = computeLayout(width, height, compact, contour.texture.emblemAspect, false)
    expect(engine.layout.mode).toBe('none')
    expect(engine.liftPx).toBe(0) // centred: the slot's centre is the stage's
    expect(Math.abs(slotPx - engine.emblemPx)).toBeLessThan(0.5)
  })

  it('uses the emblem aspect of the relief texture', () => {
    for (const aspect of [...aspects, ...formulas.map((f) => f[2])]) {
      expect(Math.abs(aspect - contour.texture.emblemAspect)).toBeLessThan(0.0001)
    }
  })
})
