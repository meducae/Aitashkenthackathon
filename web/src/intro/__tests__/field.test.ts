import { describe, expect, it } from 'vitest'
import { DURATION, FIELD_LEVEL, PHASE, fieldFlow, sampleRest, sampleTimeline } from '../timeline'

const at = (t: number) => sampleTimeline(t)

describe('the ASCII field behind the emblem (decision 57)', () => {
  it('A: starts from silence and settles into a quiet field before the emblem digitises', () => {
    expect(at(0).field).toBe(0)
    expect(at(1.25).field).toBeCloseTo(FIELD_LEVEL.quiet, 6)
    expect(at(PHASE.edge1).field).toBeCloseTo(FIELD_LEVEL.quiet, 6)
  })

  it('B: rises with the computational emblem and holds through the scan', () => {
    expect(at((PHASE.edge1 + PHASE.scanStart) / 2).field).toBeGreaterThan(FIELD_LEVEL.quiet)
    expect(at(PHASE.scanStart).field).toBeCloseTo(FIELD_LEVEL.computational, 6)
    expect(at(PHASE.scanEnd).field).toBeCloseTo(FIELD_LEVEL.computational, 6)
  })

  it('C: calms as the emblem turns physical, and moves slower', () => {
    expect(at(PHASE.resolve).field).toBeCloseTo(FIELD_LEVEL.physical, 6)
    expect(fieldFlow(PHASE.resolve)).toBeLessThan(fieldFlow(PHASE.scanStart) / 3)
    expect(fieldFlow(1.0)).toBeLessThan(fieldFlow(PHASE.scanStart))
  })

  it('D: dissolves while the emblem travels and is gone before the hand-over', () => {
    expect(at(PHASE.travelStart).field).toBeCloseTo(FIELD_LEVEL.physical, 6)
    expect(at((PHASE.travelStart + PHASE.travelEnd) / 2).field).toBeLessThan(FIELD_LEVEL.physical)
    expect(at(PHASE.travelEnd).field).toBe(0)
    expect(at(DURATION).field).toBe(0)
    expect(sampleRest(0).field).toBe(0) // the sign-in rest starts from the field-less final frame
  })

  it('never outshines its phase: the level stays within the computational peak, never negative', () => {
    for (let t = 0; t <= DURATION; t += 1 / 120) {
      const { field } = at(t)
      expect(field).toBeGreaterThanOrEqual(0)
      expect(field).toBeLessThanOrEqual(FIELD_LEVEL.computational + 1e-9)
    }
  })

  it('has a clock that only moves forward and never jumps when the pace changes', () => {
    let previous = at(0).fieldTime
    expect(previous).toBe(0)
    for (let t = 1 / 240; t <= DURATION; t += 1 / 240) {
      const now = at(t).fieldTime
      expect(now).toBeGreaterThan(previous)
      expect(now - previous).toBeLessThan((1 / 240) * 1.01) // flow never exceeds 1
      previous = now
    }
  })

  it('adds no time to the intro', () => {
    expect(DURATION).toBe(7.4)
  })
})
