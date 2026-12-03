import { describe, expect, it } from 'vitest'
import { cameFromEntry, cameFromIntro, FROM_INTRO, FROM_SIGN_IN } from './introHandover'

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
    expect(Object.isFrozen(FROM_SIGN_IN)).toBe(true)
  })

  it('counts an entry into the workspace from the intro or from a sign-in, in this page load only', () => {
    expect(cameFromEntry(FROM_INTRO)).toBe(true)
    expect(cameFromEntry(FROM_SIGN_IN)).toBe(true)
    expect(cameFromIntro(FROM_SIGN_IN)).toBe(false) // a sign-in is not the intro
    for (const other of [null, undefined, 'kirish', {}, { from: 'kirish' }, { from: 'kirish', load: FROM_SIGN_IN.load + 1 }, { from: 'uzex', load: FROM_SIGN_IN.load }]) {
      expect(cameFromEntry(other)).toBe(false)
    }
  })
})
