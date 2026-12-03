import { describe, expect, it } from 'vitest'
import { cameFromIntro, FROM_INTRO } from './introHandover'

describe('intro hand-over state (decision 60)', () => {
  it('recognises this page load’s intro hand-over and nothing else', () => {
    expect(cameFromIntro(FROM_INTRO)).toBe(true)
    expect(cameFromIntro({ ...FROM_INTRO, back: '/uzex' })).toBe(true)
    for (const other of [null, undefined, 'intro', {}, { from: 'kirish', load: FROM_INTRO.load }, { back: '/uzex' }]) {
      expect(cameFromIntro(other)).toBe(false)
    }
  })

  it('does not count after a reload: history state survives it, the page load does not', () => {
    expect(cameFromIntro({ from: 'intro', load: FROM_INTRO.load + 1 })).toBe(false) // kept from an earlier load
    expect(cameFromIntro({ from: 'intro' })).toBe(false)
  })

  it('cannot be changed by a reader', () => {
    expect(Object.isFrozen(FROM_INTRO)).toBe(true)
  })
})
