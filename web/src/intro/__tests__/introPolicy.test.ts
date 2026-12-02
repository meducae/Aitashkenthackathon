import { describe, expect, it } from 'vitest'
import { decideIntro, LOCAL_KEY, REPLAY_AFTER_MS, SESSION_KEY, type IntroEnvironment } from '../introPolicy'

const NOW = 1_800_000_000_000

function store(entries: Record<string, string> = {}): Pick<Storage, 'getItem'> {
  return { getItem: (k) => entries[k] ?? null }
}

function env(over: Partial<IntroEnvironment> = {}): IntroEnvironment {
  return {
    search: '',
    hash: '',
    isDev: false,
    reducedMotion: false,
    saveData: false,
    webgl: true,
    now: NOW,
    session: store(),
    local: store(),
    consumed: false,
    ...over,
  }
}

describe('decideIntro', () => {
  it('plays the full sequence on a first visit', () => {
    expect(decideIntro(env())).toEqual({ mode: 'full', reason: 'first-visit', webgl: true })
  })

  it('does not replay within the same session', () => {
    expect(decideIntro(env({ session: store({ [SESSION_KEY]: '1' }) })).reason).toBe('already-played-session')
  })

  it('does not replay within 24 h across sessions, and replays after', () => {
    const recent = store({ [LOCAL_KEY]: String(NOW - REPLAY_AFTER_MS + 60_000) })
    const old = store({ [LOCAL_KEY]: String(NOW - REPLAY_AFTER_MS - 60_000) })
    expect(decideIntro(env({ local: recent })).mode).toBe('static')
    expect(decideIntro(env({ local: old })).mode).toBe('full')
  })

  it('ignores a malformed or future timestamp', () => {
    expect(decideIntro(env({ local: store({ [LOCAL_KEY]: 'nope' }) })).mode).toBe('full')
    expect(decideIntro(env({ local: store({ [LOCAL_KEY]: String(NOW + 3_600_000) }) })).mode).toBe('full')
  })

  it('shows the static composition on a deep link so the browser can scroll to the section', () => {
    expect(decideIntro(env({ hash: '#jarayon' }))).toMatchObject({ mode: 'static', reason: 'deep-link' })
    expect(decideIntro(env({ hash: '#' })).mode).toBe('full')
    // A deep link wins over ?intro=replay: the page must not play and then jump to the section.
    expect(decideIntro(env({ search: '?intro=replay', hash: '#jarayon' })).reason).toBe('deep-link')
  })

  it('never replays on internal navigation back to the homepage', () => {
    expect(decideIntro(env({ consumed: true }))).toMatchObject({ mode: 'static', reason: 'consumed' })
    expect(decideIntro(env({ consumed: true, search: '?intro=replay' })).reason).toBe('consumed')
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
    const played = store({ [SESSION_KEY]: '1' })
    expect(decideIntro(env({ search: '?intro=replay', session: played })).reason).toBe('forced')
    expect(decideIntro(env({ search: '?intro=off' })).reason).toBe('disabled-by-param')
  })

  it('only allows the debug scrubber in development', () => {
    expect(decideIntro(env({ search: '?intro=debug', isDev: true })).mode).toBe('debug')
    expect(decideIntro(env({ search: '?intro=debug', isDev: false })).mode).toBe('full')
  })

  it('survives storage that throws', () => {
    const throwing = {
      getItem: () => {
        throw new Error('SecurityError')
      },
    }
    expect(decideIntro(env({ session: throwing, local: throwing })).mode).toBe('full')
    expect(decideIntro(env({ session: null, local: null })).mode).toBe('full')
  })
})
