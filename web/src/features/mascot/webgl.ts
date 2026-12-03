/**
 * Detects WebGL without keeping a context alive (browsers cap how many a page may hold). Ported unchanged in behaviour
 * from KUBI (UZEX-final, features/mascot/webgl.ts).
 */
let probed: boolean | undefined

/** Probed once per page: every probe creates (and loses) a context, and browsers cap how many a page may hold. */
export function supportsWebGL(): boolean {
  probed ??= probe()
  return probed
}

/** Live 3D engines on the page; more mascots than this stay static, so they never crowd the browser's context cap. */
export const MAX_LIVE_ENGINES = 3
let live = 0

/** Takes one of the engine slots; returns a release function, or null when all are taken. */
export function acquireEngineSlot(): (() => void) | null {
  if (live >= MAX_LIVE_ENGINES) return null
  live += 1
  let released = false
  return () => {
    if (released) return
    released = true
    live -= 1
  }
}

function probe(): boolean {
  try {
    const canvas = document.createElement('canvas')
    const context = canvas.getContext('webgl2') ?? canvas.getContext('webgl')
    if (!context) return false
    context.getExtension('WEBGL_lose_context')?.loseContext()
    return true
  } catch {
    return false
  }
}

/** Live match of a media query; false without matchMedia (tests, old browsers). */
export function watchMedia(query: string, onChange: () => void): () => void {
  const media = typeof window.matchMedia === 'function' ? window.matchMedia(query) : null
  media?.addEventListener('change', onChange)
  return () => media?.removeEventListener('change', onChange)
}

export function matchesMedia(query: string): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia(query).matches
}
