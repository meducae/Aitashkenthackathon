import { afterEach, describe, expect, it, vi } from 'vitest'
import { cubicBezier, easeStandard, FLIGHT_MS, flyThenOpen } from './flight'

/** A camera stub: records the flight and lands when told. */
function camera() {
  const listeners: (() => void)[] = []
  return {
    once: vi.fn((_type: 'moveend', listener: () => void) => {
      listeners.push(listener)
    }),
    fitBounds: vi.fn(),
    getBearing: () => -12,
    land: () => listeners.splice(0).forEach((l) => l()),
  }
}

const REGION: [number, number, number, number] = [69.1, 41.2, 69.5, 41.5]

afterEach(() => {
  vi.useRealTimers()
})

describe('flyThenOpen (the hero map’s region click)', () => {
  it('opens at once under reduced motion: no flight', () => {
    const cam = camera()
    const open = vi.fn()
    expect(flyThenOpen({ busy: false, cancelled: false }, cam, REGION, open, { reduced: true, pitch: 50 })).toBe(true)
    expect(open).toHaveBeenCalledTimes(1)
    expect(cam.fitBounds).not.toHaveBeenCalled()
  })

  it('flies into the region with the standard easing, opens once it lands, and a second click opens nothing more', () => {
    vi.useFakeTimers()
    const cam = camera()
    const open = vi.fn()
    const state = { busy: false, cancelled: false }
    flyThenOpen(state, cam, REGION, open, { reduced: false, pitch: 50 })
    expect(cam.fitBounds).toHaveBeenCalledWith(REGION, expect.objectContaining({ duration: FLIGHT_MS, pitch: 50, bearing: -12, easing: easeStandard }))
    expect(open).not.toHaveBeenCalled()
    expect(flyThenOpen(state, cam, REGION, open, { reduced: false, pitch: 50 })).toBe(false)
    cam.land()
    expect(open).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(FLIGHT_MS + 500)
    expect(open).toHaveBeenCalledTimes(1)
  })

  it('opens after the flight even when the camera never reports landing, and never once the map is gone', () => {
    vi.useFakeTimers()
    const open = vi.fn()
    flyThenOpen({ busy: false, cancelled: false }, camera(), REGION, open, { reduced: false, pitch: 50 })
    vi.advanceTimersByTime(FLIGHT_MS + 400)
    expect(open).toHaveBeenCalledTimes(1)
    const gone = { busy: false, cancelled: false }
    const never = vi.fn()
    flyThenOpen(gone, camera(), REGION, never, { reduced: false, pitch: 50 })
    gone.cancelled = true
    vi.advanceTimersByTime(FLIGHT_MS + 400)
    expect(never).not.toHaveBeenCalled()
  })

  it('opens at once without a camera or the region’s bounds (no WebGL)', () => {
    const open = vi.fn()
    flyThenOpen({ busy: false, cancelled: false }, null, null, open, { reduced: false, pitch: 50 })
    expect(open).toHaveBeenCalledTimes(1)
  })
})

describe('cubicBezier (the motion tokens’ easing)', () => {
  it('runs from 0 to 1, rising, and is linear for the linear curve', () => {
    expect(easeStandard(0)).toBe(0)
    expect(easeStandard(1)).toBe(1)
    const ys = [0.1, 0.3, 0.5, 0.7, 0.9].map(easeStandard)
    expect(ys.every((y, i) => i === 0 || y > ys[i - 1])).toBe(true)
    expect(cubicBezier([0, 0, 1, 1])(0.5)).toBeCloseTo(0.5, 3)
  })
})
