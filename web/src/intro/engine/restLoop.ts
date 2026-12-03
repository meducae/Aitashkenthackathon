/**
 * The rest loop of the sign-in page's emblem (decision 55): draws the rest at most `frameMs` apart, stopped while the
 * tab is hidden or the host is off screen, and resumed where it left (time while stopped is not counted). It has its
 * own animation-frame handle, so it never touches the sequence's loop on `/`. The clock, frames, document and observer
 * are injected, so it is unit-tested without WebGL (__tests__/restLoop.test.ts).
 */
export interface RestLoopDeps {
  /** Draws the rest at `s` seconds; false when drawing failed, which stops the loop for good. */
  draw: (s: number) => boolean
  /** Element whose visibility on screen gates the loop. */
  host: Element
  frameMs?: number
  win?: Pick<Window, 'requestAnimationFrame' | 'cancelAnimationFrame'>
  doc?: Pick<Document, 'hidden' | 'addEventListener' | 'removeEventListener'>
  Observer?: typeof IntersectionObserver
}

export interface RestLoop {
  /** Draws the rest's first frame at once, then runs; false when that frame failed. */
  start(): boolean
  /** Ends the rest (playback or a seek took over). */
  stop(): void
  /** Draws the current rest frame again (after a resize), if resting. */
  redraw(): void
  readonly active: boolean
  dispose(): void
}

export function createRestLoop({
  draw,
  host,
  frameMs = 1000 / 30,
  win = window,
  doc = document,
  Observer = typeof IntersectionObserver === 'function' ? IntersectionObserver : undefined,
}: RestLoopDeps): RestLoop {
  let active = false
  let disposed = false
  let elapsed = 0
  let last = 0
  let raf = 0
  let onScreen = true
  let observer: IntersectionObserver | null = null

  const running = () => active && onScreen && !doc.hidden && !disposed

  function halt() {
    if (raf) win.cancelAnimationFrame(raf)
    raf = 0
    last = 0
  }

  function fail() {
    active = false
    halt()
  }

  function tick(now: number) {
    raf = 0
    if (!running()) return
    if (last === 0) last = now
    else if (now - last >= frameMs - 1) {
      elapsed += (now - last) / 1000
      last = now
      if (!draw(elapsed)) {
        fail()
        return
      }
    }
    raf = win.requestAnimationFrame(tick)
  }

  function resume() {
    if (!running() || raf) return
    last = 0
    raf = win.requestAnimationFrame(tick)
  }

  function onVisibility() {
    if (!active) return
    if (doc.hidden) halt()
    else resume()
  }
  doc.addEventListener('visibilitychange', onVisibility)

  return {
    start() {
      if (disposed) return false
      if (active) return true
      active = true
      elapsed = 0
      if (!draw(0)) {
        fail()
        return false
      }
      if (!observer && Observer && !disposed) {
        observer = new Observer((entries) => {
          if (!active) return
          onScreen = entries[entries.length - 1]?.isIntersecting ?? true
          if (onScreen) resume()
          else halt()
        })
        observer.observe(host)
      }
      resume()
      return active
    },
    stop() {
      active = false
      halt()
    },
    redraw() {
      if (active && !disposed && !draw(elapsed)) fail()
    },
    get active() {
      return active
    },
    dispose() {
      if (disposed) return
      disposed = true
      active = false
      halt()
      observer?.disconnect()
      doc.removeEventListener('visibilitychange', onVisibility)
    },
  }
}
