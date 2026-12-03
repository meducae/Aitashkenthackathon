/**
 * Decides how the intro plays. Pure, so it is unit-tested.
 *
 * Policy (decision 55, the user: "intro qolishi kerak umuman yashirmasligi kerak")
 *  - `/` plays the full sequence on every load, for every visitor, signed in or not. Nothing is remembered between
 *    loads, visits or navigations: no once-per-session or 24 h limit.
 *  - prefers-reduced-motion, Save-Data and missing WebGL2 get the static final composition, an accessibility fallback
 *    that stays on screen with a continue action (the page's), never a redirect; ?intro=replay does not override them.
 *  - ?intro=off shows the static composition too; ?intro=debug (dev only) opens the scrubber.
 */
export type IntroMode = 'full' | 'static' | 'debug'

export type IntroReason =
  | 'every-load'
  | 'forced'
  | 'debug'
  | 'disabled-by-param'
  | 'reduced-motion'
  | 'save-data'
  | 'no-webgl'

export interface IntroDecision {
  mode: IntroMode
  reason: IntroReason
  /** WebGL2 is usable: the static composition can still be rendered in 3D. */
  webgl: boolean
}

export interface IntroEnvironment {
  search: string
  isDev: boolean
  reducedMotion: boolean
  saveData: boolean
  webgl: boolean
}

export function decideIntro(env: IntroEnvironment): IntroDecision {
  const param = new URLSearchParams(env.search).get('intro')
  const { webgl } = env
  if (param === 'debug' && env.isDev && webgl) return { mode: 'debug', reason: 'debug', webgl }
  if (param === 'off') return { mode: 'static', reason: 'disabled-by-param', webgl }
  if (!webgl) return { mode: 'static', reason: 'no-webgl', webgl }
  if (env.reducedMotion) return { mode: 'static', reason: 'reduced-motion', webgl }
  if (env.saveData) return { mode: 'static', reason: 'save-data', webgl }
  if (param === 'replay') return { mode: 'full', reason: 'forced', webgl }
  return { mode: 'full', reason: 'every-load', webgl }
}

/* ---------------------------------------------------------------- runtime */

let consumed = false

/**
 * IntroExperience reports here when a sequence starts, is skipped or gives up. Since decision 55 the record decides
 * nothing and nothing is stored: the next load or mount plays again.
 */
export function markIntroConsumed() {
  consumed = true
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
  return {
    search: window.location.search,
    isDev: import.meta.env.DEV,
    reducedMotion: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false,
    saveData: nav.connection?.saveData === true,
    webgl: detectWebGL2(),
  }
}
