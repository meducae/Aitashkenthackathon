/**
 * Decides whether the full intro plays. Pure apart from the storage helpers, so it is unit-tested.
 *
 * Replay policy
 *  - Full sequence: once per browser session, and at most once per 24 h across sessions.
 *  - Internal navigation back to "/" never replays it (consumed flag, see markIntroConsumed).
 *  - prefers-reduced-motion, Save-Data and missing WebGL2 get the static final composition;
 *    ?intro=replay does not override them.
 *  - A deep link (/#section) gets the static composition, so the browser can scroll to the section.
 *  - ?intro=replay forces the sequence, ?intro=off disables it, ?intro=debug (dev only) opens the scrubber.
 */
export type IntroMode = 'full' | 'static' | 'debug'

export type IntroReason =
  | 'first-visit'
  | 'forced'
  | 'debug'
  | 'disabled-by-param'
  | 'reduced-motion'
  | 'save-data'
  | 'no-webgl'
  | 'already-played-session'
  | 'played-recently'
  | 'consumed'
  | 'deep-link'

export interface IntroDecision {
  mode: IntroMode
  reason: IntroReason
  /** WebGL2 is usable: the static composition can still be rendered in 3D. */
  webgl: boolean
}

export interface IntroEnvironment {
  search: string
  /** URL fragment: a visitor arriving at /#section wants that section, not the intro. */
  hash: string
  isDev: boolean
  reducedMotion: boolean
  saveData: boolean
  webgl: boolean
  now: number
  session: Pick<Storage, 'getItem'> | null
  local: Pick<Storage, 'getItem'> | null
  /** Already handled during this page lifetime (SPA navigation back to the homepage). */
  consumed: boolean
}

export const SESSION_KEY = 'intro:v1:played'
export const LOCAL_KEY = 'intro:v1:last-played'
export const REPLAY_AFTER_MS = 24 * 60 * 60 * 1000

export function decideIntro(env: IntroEnvironment): IntroDecision {
  const param = new URLSearchParams(env.search).get('intro')
  const { webgl } = env
  if (param === 'debug' && env.isDev && webgl) return { mode: 'debug', reason: 'debug', webgl }
  if (param === 'off') return { mode: 'static', reason: 'disabled-by-param', webgl }
  if (!webgl) return { mode: 'static', reason: 'no-webgl', webgl }
  if (env.consumed) return { mode: 'static', reason: 'consumed', webgl }
  if (env.reducedMotion) return { mode: 'static', reason: 'reduced-motion', webgl }
  if (env.saveData) return { mode: 'static', reason: 'save-data', webgl }
  if (env.hash.length > 1) return { mode: 'static', reason: 'deep-link', webgl }
  if (param === 'replay') return { mode: 'full', reason: 'forced', webgl }
  if (safeGet(env.session, SESSION_KEY)) return { mode: 'static', reason: 'already-played-session', webgl }
  const last = Number(safeGet(env.local, LOCAL_KEY))
  // A timestamp in the future (clock changed) is ignored rather than suppressing the intro.
  if (Number.isFinite(last) && last > 0 && last <= env.now && env.now - last < REPLAY_AFTER_MS) {
    return { mode: 'static', reason: 'played-recently', webgl }
  }
  return { mode: 'full', reason: 'first-visit', webgl }
}

function safeGet(storage: Pick<Storage, 'getItem'> | null, key: string) {
  try {
    return storage?.getItem(key) ?? null
  } catch {
    return null // storage can throw in privacy modes
  }
}

/* ---------------------------------------------------------------- runtime */

let consumed = false

/** Called when playback starts: later homepage mounts in this page lifetime render the static state. */
export function markIntroConsumed(now = Date.now()) {
  consumed = true
  // Separate attempts: one storage failing must not skip the other.
  // When both fail, the in-memory flag still prevents replays during navigation.
  try {
    window.sessionStorage.setItem(SESSION_KEY, '1')
  } catch {
    /* unavailable in this context */
  }
  try {
    window.localStorage.setItem(LOCAL_KEY, String(now))
  } catch {
    /* unavailable in this context */
  }
}

export function isIntroConsumed() {
  return consumed
}

/** Test hook. */
export function resetIntroRuntime() {
  consumed = false
}

let webglSupport: boolean | null = null

export function detectWebGL2(): boolean {
  if (webglSupport !== null) return webglSupport
  try {
    const canvas = document.createElement('canvas')
    // failIfMajorPerformanceCaveat rejects software rasterisers, where the intro would stutter.
    const gl = canvas.getContext('webgl2', { failIfMajorPerformanceCaveat: true })
    webglSupport = !!gl
    gl?.getExtension('WEBGL_lose_context')?.loseContext()
  } catch {
    webglSupport = false
  }
  return webglSupport
}

export function readIntroEnvironment(): IntroEnvironment {
  const nav = navigator as Navigator & { connection?: { saveData?: boolean } }
  const storage = (name: 'sessionStorage' | 'localStorage') => {
    try {
      return window[name]
    } catch {
      return null
    }
  }
  return {
    search: window.location.search,
    hash: window.location.hash,
    isDev: import.meta.env.DEV,
    reducedMotion: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false,
    saveData: nav.connection?.saveData === true,
    webgl: detectWebGL2(),
    now: Date.now(),
    session: storage('sessionStorage'),
    local: storage('localStorage'),
    consumed,
  }
}
