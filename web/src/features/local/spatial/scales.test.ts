import { describe, expect, it } from 'vitest'
import { divergingClasses } from './scales'

describe('divergingClasses', () => {
  it('puts zero in the middle class, keeps each sign on its own side and the largest magnitude at the ends', () => {
    const { classes, bound } = divergingClasses(new Map([['a', -4], ['b', -0.1], ['c', 0], ['d', 0.1], ['e', 2], ['f', 4]]))
    expect(bound).toBe(4)
    expect(Object.fromEntries(classes)).toEqual({ a: 0, b: 1, c: 2, d: 3, e: 3, f: 4 })
  })

  it('takes a given bound (a series-wide domain), and leaves every value in the middle when all are zero', () => {
    expect(Object.fromEntries(divergingClasses(new Map([['a', 1], ['b', -8]]), 8).classes)).toEqual({ a: 3, b: 0 })
    expect(Object.fromEntries(divergingClasses(new Map([['a', 0], ['b', Number.NaN]])).classes)).toEqual({ a: 2 })
  })
})
