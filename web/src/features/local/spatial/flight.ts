/**
 * The hero map's region click (the user's request: «… o‘sha map animatsiya bo‘lib mahalliyga avtomatik o‘tar edi»): the
 * camera flies into the region, then the page opens it on /hududlar. Pure orchestration over the camera, so it is
 * tested without WebGL.
 * - With reduced motion (or no camera) it opens at once.
 * - A second click while a flight is under way never opens twice.
 * - If the camera never reports landing, the page still opens a little after the flight's length; once the map is gone
 *   (the page left by other means), nothing opens.
 */
import { EASE_STANDARD } from '../../../design-system/motion'

/** The flight's length, in milliseconds. */
export const FLIGHT_MS = 700

/** A cubic-bezier curve as a function of time t ∈ [0, 1] (CSS's definition), for MapLibre's camera easing. */
export function cubicBezier([x1, y1, x2, y2]: readonly [number, number, number, number]): (t: number) => number {
  const cx = 3 * x1
  const bx = 3 * (x2 - x1) - cx
  const ax = 1 - cx - bx
  const cy = 3 * y1
  const by = 3 * (y2 - y1) - cy
  const ay = 1 - cy - by
  const x = (s: number) => ((ax * s + bx) * s + cx) * s
  const y = (s: number) => ((ay * s + by) * s + cy) * s
  return (t: number) => {
    if (t <= 0) return 0
    if (t >= 1) return 1
    // x(s) is monotonic on [0, 1] for these curves: bisection finds s with x(s) = t.
    let lo = 0
    let hi = 1
    let s = t
    for (let i = 0; i < 32; i++) {
      s = (lo + hi) / 2
      if (x(s) < t) lo = s
      else hi = s
    }
    return y(s)
  }
}

/** The motion tokens' standard easing (--tz-ease-standard, EASE_STANDARD). */
export const easeStandard = cubicBezier(EASE_STANDARD)

/** The part of MapLibre's map the flight uses. */
export interface FlightCamera {
  once(type: 'moveend', listener: () => void): unknown
  fitBounds(bounds: [number, number, number, number], options: Record<string, unknown>): unknown
  getBearing(): number
}

/** One map's flight state: under way, and whether the map is gone. */
export interface FlightState {
  busy: boolean
  cancelled: boolean
}

/**
 * Flies `camera` into `regionBounds`, then calls `open` once; with reduced motion, no camera or no bounds it calls `open`
 * at once. Returns false (and does nothing) while a flight is already under way.
 */
export function flyThenOpen(
  state: FlightState,
  camera: FlightCamera | null,
  regionBounds: [number, number, number, number] | null,
  open: () => void,
  options: { reduced: boolean; pitch: number },
): boolean {
  if (state.busy || state.cancelled) return false
  state.busy = true
  if (options.reduced || !camera || !regionBounds) {
    open()
    return true
  }
  let landed = false
  const land = () => {
    if (landed || state.cancelled) return
    landed = true
    open()
  }
  camera.once('moveend', land)
  setTimeout(land, FLIGHT_MS + 400)
  camera.fitBounds(regionBounds, { padding: 48, pitch: options.pitch, bearing: camera.getBearing(), duration: FLIGHT_MS, easing: easeStandard, essential: false })
  return true
}
