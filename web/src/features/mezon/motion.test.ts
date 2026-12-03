import { describe, expect, it } from 'vitest'
import { MARK } from './shape'
import { MEZON_STATES, MezonMotion, SPRING_KEYS, stillPose, type MezonPose, type MezonState } from './motion'

const TAU = Math.PI * 2
const FRAME = 1000 / 60

/** Advances frame by frame from `from` to `to` (ms) and returns every pose. */
function run(m: MezonMotion, from: number, to: number): MezonPose[] {
  const poses: MezonPose[] = []
  for (let t = from; t <= to; t += FRAME) poses.push(m.advance(t))
  return poses
}

/** Frames until the motion is at rest, starting at `from`; fails if it never rests within 8 s. */
function untilRest(m: MezonMotion, from: number): { poses: MezonPose[]; end: number } {
  const poses: MezonPose[] = []
  let t = from
  for (; t < from + 8000; t += FRAME) {
    poses.push(m.advance(t))
    if (!m.busy()) return { poses, end: t }
  }
  throw new Error('the motion never came to rest')
}

const expectPose = (actual: MezonPose, expected: MezonPose) => {
  for (const k of [...SPRING_KEYS, 'breath', 'blink', 'pulse'] as const) expect(actual[k], k).toBeCloseTo(expected[k], 2)
}

describe('Mezon motion', () => {
  it('kutish: a breath, then the focus points scan the trace left to right and blink, then rest', () => {
    const m = new MezonMotion()
    m.enter('kutish', 0)
    const { poses, end } = untilRest(m, 0)
    expect(Math.max(...poses.map((p) => p.breath))).toBeGreaterThan(0.95)
    const gaze = poses.map((p) => p.gazeX)
    const leftmost = gaze.indexOf(Math.min(...gaze))
    const rightmost = gaze.indexOf(Math.max(...gaze))
    expect(gaze[leftmost]).toBeLessThan(-0.05)
    expect(gaze[rightmost]).toBeGreaterThan(0.05)
    expect(leftmost).toBeLessThan(rightmost) // left to right, once
    expect(Math.min(...poses.map((p) => p.gazeY))).toBeLessThan(-0.04) // looking down at the trace
    expect(Math.max(...poses.map((p) => p.blink))).toBeGreaterThan(0.9)
    expect(end).toBeLessThan(4500)
    expectPose(m.advance(end + 1000), stillPose('kutish'))
    expect(m.busy()).toBe(false)
  })

  it('tanlash: winds back, turns once past the mark and settles, then the focus points lock on and it holds still', () => {
    const m = new MezonMotion()
    m.enter('kutish', 0)
    untilRest(m, 0)
    m.enter('tanlash', 10_000)
    const early = run(m, 10_000, 10_170)
    expect(Math.min(...early.map((p) => p.ring))).toBeLessThan(-0.1) // anticipation
    expect(Math.max(...early.map((p) => p.lean))).toBeGreaterThan(0.05) // leans back first
    expect(Math.max(...early.map((p) => p.focus))).toBeGreaterThan(1.05) // the points widen
    const { poses, end } = untilRest(m, 10_170 + FRAME)
    expect(Math.max(...poses.map((p) => p.ring))).toBeGreaterThan(TAU + 0.1) // overshoot
    expect(Math.min(...poses.map((p) => p.lean))).toBeLessThan(-0.05) // thrown forward with the turn
    const rest = m.advance(end + 100)
    expect(rest.ring).toBe(0) // a whole turn on: the same place
    expectPose(rest, stillPose('tanlash'))
    m.enter('tanlash', end + 200) // the same state and key: nothing moves
    m.advance(end + 216)
    expect(m.busy()).toBe(false)
  })

  it('tanlash: a new selection turns the ring once more', () => {
    const m = new MezonMotion()
    m.enter('tanlash', 0, 'a')
    const first = untilRest(m, 0)
    m.enter('tanlash', first.end + 100, 'a')
    m.advance(first.end + 116)
    expect(m.busy()).toBe(false)
    m.enter('tanlash', first.end + 200, 'b')
    const { poses } = untilRest(m, first.end + 200)
    expect(Math.max(...poses.map((p) => p.ring))).toBeGreaterThan(Math.PI)
  })

  it('dalil_tayyor: the lens clears with a pulse, the evidence point pops on and the points look at it', () => {
    const m = new MezonMotion()
    m.enter('kutish', 0)
    untilRest(m, 0)
    m.enter('dalil_tayyor', 10_000)
    const { poses, end } = untilRest(m, 10_000)
    expect(poses[1]!.pulse).toBeGreaterThan(0.8)
    expect(poses.slice(0, 10).every((p) => p.mark < 0.01)).toBe(true) // the point lights after the lens
    expect(Math.max(...poses.map((p) => p.mark))).toBeGreaterThan(1.1) // it pops
    const rest = m.advance(end + 100)
    expectPose(rest, stillPose('dalil_tayyor'))
    expect(rest.clarity).toBe(1)
    expect(rest.gazeX).toBeGreaterThan(0)
    expect(Math.sign(rest.gazeX)).toBe(Math.sign(MARK.x))
    m.enter('kutish', end + 200)
    const back = untilRest(m, end + 200)
    expectPose(m.advance(back.end + 100), stillPose('kutish'))
  })

  it('every state comes to rest within a few seconds and never loops', () => {
    for (const state of MEZON_STATES) {
      const m = new MezonMotion()
      m.enter(state, 0, 'x')
      const { end } = untilRest(m, 0)
      expect(end, state).toBeLessThan(4500)
      expectPose(m.advance(end + 2000), stillPose(state))
    }
  })

  it('jumps to where the motion would be after a long gap (off screen), without simulating it', () => {
    const m = new MezonMotion()
    m.enter('kutish', 0)
    m.advance(16)
    m.enter('tanlash', 20, 'k')
    const at = m.advance(30_000)
    expect(m.busy()).toBe(false)
    expectPose(at, stillPose('tanlash'))
  })

  it('the still pose of each state is the rest pose the motion settles into', () => {
    const states: MezonState[] = ['kutish', 'tanlash', 'dalil_tayyor']
    for (const state of states) {
      const still = stillPose(state)
      expect(still.breath + still.blink + still.pulse + still.squash + still.lean + still.ring).toBe(0)
    }
    expect(stillPose('dalil_tayyor').mark).toBe(1)
    expect(stillPose('kutish').mark).toBe(0)
  })
})
