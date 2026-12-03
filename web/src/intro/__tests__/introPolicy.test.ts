import { describe, expect, it } from 'vitest'
import { decideIntro, isIntroConsumed, markIntroConsumed, resetIntroRuntime, type IntroEnvironment } from '../introPolicy'

function env(over: Partial<IntroEnvironment> = {}): IntroEnvironment {
  return {
    search: '',
    isDev: false,
    reducedMotion: false,
    saveData: false,
    webgl: true,
    ...over,
  }
}

describe('decideIntro', () => {
  it('plays the full sequence on every load (decision 55: the intro is never hidden)', () => {
    expect(decideIntro(env())).toEqual({ mode: 'full', reason: 'every-load', webgl: true })
  })

  it('plays again after it has played: nothing about earlier loads, visits or navigations counts', () => {
    resetIntroRuntime()
    expect(decideIntro(env()).mode).toBe('full')
    markIntroConsumed() // what IntroExperience reports when a sequence starts or is skipped
    expect(isIntroConsumed()).toBe(true)
    expect(decideIntro(env())).toEqual({ mode: 'full', reason: 'every-load', webgl: true })
    resetIntroRuntime()
  })

  it('stores nothing when a sequence starts, so a later visit cannot be told apart from a first one', () => {
    expectNoStorageWrites(() => markIntroConsumed())
  })

  it('respects reduced motion and Save-Data, even with ?intro=replay', () => {
    expect(decideIntro(env({ reducedMotion: true })).reason).toBe('reduced-motion')
    expect(decideIntro(env({ saveData: true })).reason).toBe('save-data')
    expect(decideIntro(env({ reducedMotion: true, search: '?intro=replay' })).reason).toBe('reduced-motion')
    expect(decideIntro(env({ saveData: true, search: '?intro=replay' })).reason).toBe('save-data')
  })

  it('reports missing WebGL2 so the still image is used', () => {
    expect(decideIntro(env({ webgl: false }))).toEqual({ mode: 'static', reason: 'no-webgl', webgl: false })
    expect(decideIntro(env({ webgl: false, search: '?intro=replay' })).reason).toBe('no-webgl')
  })

  it('handles URL overrides', () => {
    expect(decideIntro(env({ search: '?intro=replay' }))).toEqual({ mode: 'full', reason: 'forced', webgl: true })
    expect(decideIntro(env({ search: '?intro=off' })).reason).toBe('disabled-by-param')
  })

  it('only allows the debug scrubber in development', () => {
    expect(decideIntro(env({ search: '?intro=debug', isDev: true })).mode).toBe('debug')
    expect(decideIntro(env({ search: '?intro=debug', isDev: false })).mode).toBe('full')
  })
})

/** Runs `act` with recording stand-ins for both storages and expects no write to either. */
function expectNoStorageWrites(act: () => void) {
  const writes: string[] = []
  const recording = (name: string) => ({
    setItem: (key: string) => writes.push(`${name}:${key}`),
    getItem: () => null,
    removeItem: () => undefined,
    clear: () => undefined,
    key: () => null,
    length: 0,
  })
  const g = globalThis as { window?: unknown }
  const before = g.window
  g.window = { sessionStorage: recording('session'), localStorage: recording('local') }
  try {
    act()
  } finally {
    g.window = before
  }
  expect(writes).toEqual([])
}
