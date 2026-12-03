import { beforeEach, describe, expect, it } from 'vitest'
import { createRestLoop, type RestLoopDeps } from '../engine/restLoop'

// A hand-driven frame clock, document and IntersectionObserver.
let frames: Map<number, FrameRequestCallback>
let nextId: number
let cancelled: number[]
const win = {
  requestAnimationFrame(cb: FrameRequestCallback) {
    frames.set(++nextId, cb)
    return nextId
  },
  cancelAnimationFrame(id: number) {
    cancelled.push(id)
    frames.delete(id)
  },
}
/** Runs the frame callbacks due at `now`, as the browser does once per display refresh. */
function frame(now: number) {
  const due = [...frames.entries()]
  frames.clear()
  for (const [, cb] of due) cb(now)
}
/** Display refreshes every `step` ms from `from` to `to` (exclusive). */
function run(from: number, to: number, step = 1000 / 60) {
  for (let t = from; t < to; t += step) frame(t)
}

let hidden: boolean
const listeners = new Set<() => void>()
const doc = {
  get hidden() {
    return hidden
  },
  addEventListener: (_: string, fn: () => void) => void listeners.add(fn),
  removeEventListener: (_: string, fn: () => void) => void listeners.delete(fn),
}
function setHidden(value: boolean) {
  hidden = value
  for (const fn of listeners) fn()
}

let observed: { callback: IntersectionObserverCallback; disconnected: boolean } | null
class FakeObserver {
  constructor(callback: IntersectionObserverCallback) {
    observed = { callback, disconnected: false }
  }
  observe() {}
  disconnect() {
    if (observed) observed.disconnected = true
  }
}
function setOnScreen(value: boolean) {
  observed!.callback([{ isIntersecting: value } as IntersectionObserverEntry], {} as IntersectionObserver)
}

let drawn: number[]
let failAt: number
function loop(over: Partial<RestLoopDeps> = {}) {
  return createRestLoop({
    draw: (s) => {
      drawn.push(s)
      return drawn.length !== failAt
    },
    host: {} as Element,
    win,
    doc: doc as unknown as NonNullable<RestLoopDeps['doc']>,
    Observer: FakeObserver as unknown as typeof IntersectionObserver,
    ...over,
  })
}

beforeEach(() => {
  frames = new Map()
  nextId = 0
  cancelled = []
  hidden = false
  listeners.clear()
  observed = null
  drawn = []
  failAt = -1
})

describe('rest loop', () => {
  it('draws the first frame at once, then at most 30 frames a second on a 60 Hz display', () => {
    const l = loop()
    expect(l.start()).toBe(true)
    expect(drawn).toEqual([0])
    run(0, 1000)
    expect(drawn.length - 1).toBeGreaterThanOrEqual(29)
    expect(drawn.length - 1).toBeLessThanOrEqual(30)
    for (let i = 2; i < drawn.length; i++) expect(drawn[i] - drawn[i - 1]).toBeGreaterThanOrEqual(1 / 30 - 0.002)
    expect(drawn.at(-1)).toBeCloseTo(0.98, 1) // seconds of rest shown
  })

  it('stops while the tab is hidden and resumes where it left, the hidden time not counted', () => {
    const l = loop()
    l.start()
    run(0, 500)
    const before = drawn.at(-1)!
    setHidden(true)
    expect(frames.size).toBe(0)
    const count = drawn.length
    run(500, 5000)
    expect(drawn.length).toBe(count)
    setHidden(false)
    run(5000, 5500)
    expect(drawn.length).toBeGreaterThan(count)
    expect(drawn.at(-1)! - before).toBeLessThan(0.6) // about half a second more, not five
  })

  it('stops while the host is off screen and resumes on screen', () => {
    const l = loop()
    l.start()
    run(0, 200)
    setOnScreen(false)
    expect(frames.size).toBe(0)
    const count = drawn.length
    run(200, 2000)
    expect(drawn.length).toBe(count)
    setHidden(true)
    setHidden(false) // visible again but still off screen: stays stopped
    expect(frames.size).toBe(0)
    setOnScreen(true)
    run(2000, 2300)
    expect(drawn.length).toBeGreaterThan(count)
  })

  it('once stopped, ignores the observer and visibility, and never cancels a frame it does not own', () => {
    const l = loop()
    l.start()
    run(0, 100)
    l.stop()
    expect(l.active).toBe(false)
    const other = win.requestAnimationFrame(() => {}) // the sequence's loop, say
    cancelled = []
    setOnScreen(false)
    setOnScreen(true)
    setHidden(true)
    setHidden(false)
    expect(cancelled).toEqual([])
    expect([...frames.keys()]).toEqual([other])
    const count = drawn.length
    run(100, 500)
    expect(drawn.length).toBe(count)
  })

  it('a failed frame ends the rest for good', () => {
    failAt = 3
    const l = loop()
    l.start()
    run(0, 1000)
    expect(drawn).toHaveLength(3)
    expect(l.active).toBe(false)
    expect(frames.size).toBe(0)
  })

  it('a failed first frame reports false and never schedules', () => {
    failAt = 1
    const l = loop()
    expect(l.start()).toBe(false)
    expect(frames.size).toBe(0)
    expect(observed).toBeNull()
  })

  it('redraws the current frame on request only while resting', () => {
    const l = loop()
    l.redraw()
    expect(drawn).toEqual([])
    l.start()
    run(0, 300)
    const at = drawn.at(-1)
    l.redraw()
    expect(drawn.at(-1)).toBe(at)
    l.stop()
    const count = drawn.length
    l.redraw()
    expect(drawn.length).toBe(count)
  })

  it('dispose releases the frame, the observer and the listener, and nothing starts again', () => {
    const l = loop()
    l.start()
    run(0, 100)
    l.dispose()
    expect(frames.size).toBe(0)
    expect(observed!.disconnected).toBe(true)
    expect(listeners.size).toBe(0)
    expect(l.start()).toBe(false)
    run(100, 500)
    expect(frames.size).toBe(0)
  })

  it('runs without IntersectionObserver (treated as on screen)', () => {
    const l = loop({ Observer: undefined })
    l.start()
    run(0, 200)
    expect(drawn.length).toBeGreaterThan(3)
  })
})
