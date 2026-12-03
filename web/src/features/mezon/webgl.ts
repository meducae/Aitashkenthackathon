/**
 * WebGL detection, the engine cap and media queries for Mezon. The same rules as the voxel mascot's webgl.ts, which
 * goes with the robot (decision 74): probe once per page without keeping a context, and run only a few engines at once
 * so the page never reaches the browser's context cap.
 */
let probed: boolean | undefined

/** Probed once per page: every probe creates (and loses) a context. */
export function supportsWebGL(): boolean {
  probed ??= probe()
  return probed
}

/** Live 3D engines on the page; a Mezon beyond this keeps its poster. */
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

/**
 * Runs `start` once the page has loaded and is idle, so the page's own data (the prices) comes first. Returns a cancel
 * function.
 */
export function afterPageIdle(start: () => void): () => void {
  let cancelIdle = () => {}
  const idle = () => {
    if (typeof window.requestIdleCallback === 'function') {
      const id = window.requestIdleCallback(start, { timeout: 1500 })
      cancelIdle = () => window.cancelIdleCallback(id)
    } else {
      const timer = window.setTimeout(start, 300)
      cancelIdle = () => window.clearTimeout(timer)
    }
  }
  if (document.readyState === 'complete') {
    idle()
    return () => cancelIdle()
  }
  window.addEventListener('load', idle, { once: true })
  return () => {
    window.removeEventListener('load', idle)
    cancelIdle()
  }
}
