import { describe, expect, it } from 'vitest'
import { CHANGE_STEPS, changeStep, DIVERGING_CLASSES, divergingClasses, stepBounds } from './scales'

describe('changeStep', () => {
  it('bins a signed change on a fixed bound: zero alone in the middle, a non-zero change never in it', () => {
    expect(changeStep(0, 1.8)).toBe(0)
    expect(changeStep(-0.09, 1.8)).toBe(-1)
    expect(changeStep(-0.45, 1.8)).toBe(-1)
    expect(changeStep(-0.46, 1.8)).toBe(-2)
    expect(changeStep(-1.16, 1.8)).toBe(-3)
    expect(changeStep(0.68, 1.8)).toBe(2)
    expect(changeStep(1.8, 1.8)).toBe(CHANGE_STEPS)
    // Beyond the bound (a week outside the stated series) stays in the last step, never a new one.
    expect(changeStep(2.5, 1.8)).toBe(CHANGE_STEPS)
    expect(changeStep(0.5, 0)).toBe(0)
  })

  it('states the step bounds a side for a legend', () => {
    expect(stepBounds(1.8)).toEqual([0.45, 0.9, 1.35, 1.8])
  })
})

describe('divergingClasses', () => {
  it('puts zero alone in the middle class, keeps each sign on its own side and the largest magnitude at the ends', () => {
    const { classes, bound } = divergingClasses(new Map([['a', -4], ['b', -0.1], ['c', 0], ['d', 0.1], ['e', 2], ['f', 4]]))
    expect(bound).toBe(4)
    expect(DIVERGING_CLASSES).toBe(9)
    expect(Object.fromEntries(classes)).toEqual({ a: 0, b: 3, c: 4, d: 5, e: 6, f: 8 })
  })

  it('takes a given bound (a series-wide domain), and leaves every value in the middle when all are zero', () => {
    expect(Object.fromEntries(divergingClasses(new Map([['a', 1], ['b', -8]]), 8).classes)).toEqual({ a: 5, b: 0 })
    expect(Object.fromEntries(divergingClasses(new Map([['a', 0], ['b', Number.NaN]])).classes)).toEqual({ a: 4 })
  })
})
