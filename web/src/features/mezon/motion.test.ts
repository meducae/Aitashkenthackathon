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

  it("every state's own motion comes to rest within a few seconds (the idle loop goes on, below)", () => {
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

  it('never freezes: after the state has settled, the idle loop floats, breathes, looks around, sweeps the ring and blinks', () => {
    const m = new MezonMotion()
    m.enter('kutish', 0)
    const { end } = untilRest(m, 0)
    const poses = run(m, end, end + 18_000)
    const range = (f: (p: MezonPose) => number) => Math.max(...poses.map(f)) - Math.min(...poses.map(f))
    expect(range((p) => p.idle.bob)).toBeGreaterThan(0.05)
    expect(range((p) => p.idle.breath)).toBeGreaterThan(0.9)
    expect(range((p) => p.idle.yaw)).toBeGreaterThan(0.1)
    expect(range((p) => p.idle.pitch)).toBeGreaterThan(0.05)
    expect(range((p) => p.idle.spin)).toBeGreaterThan(0.4)
    expect(Math.max(...poses.map((p) => p.idle.blink))).toBeGreaterThan(0.9)
    expect(Math.max(...poses.map((p) => p.idle.glint))).toBeGreaterThan(0.9)
    expect(Math.max(...poses.map((p) => Math.abs(p.idle.yaw)))).toBeLessThan(0.2) // a few degrees, not a spin
    // Three frames half a second apart are three different poses.
    const [a, b, c] = [0, 500, 1000].map((d) => m.advance(end + 18_100 + d))
    expect(new Set([a!.idle.yaw, b!.idle.yaw, c!.idle.yaw]).size).toBe(3)
    expect(new Set([a!.idle.bob, b!.idle.bob, c!.idle.bob]).size).toBe(3)
  })

  /**
   * Two motions in step frame by frame from kutish at rest, both entering the same states; `act` applies to one only, so
   * the difference in the look is what `act` did.
   */
  function twin(act: (m: MezonMotion) => void) {
    const pair = [new MezonMotion(), new MezonMotion()] as const
    for (const m of pair) {
      m.enter('kutish', 0)
      untilRest(m, 0)
      m.advance(9000)
    }
    act(pair[1])
    let clock = 9000
    const diff = (at: number) => {
      let poses = pair.map((m) => m.advance(clock))
      for (; clock < at; clock = Math.min(at, clock + FRAME)) poses = pair.map((m) => m.advance(Math.min(at, clock + FRAME)))
      const [p, q] = poses as [MezonPose, MezonPose]
      return { yaw: q.idle.yaw - p.idle.yaw, pitch: q.idle.pitch - p.idle.pitch, acted: q }
    }
    const enter = (state: MezonState, at: number, key?: unknown) => {
      diff(at)
      for (const m of pair) m.enter(state, at, key)
    }
    return { diff, enter }
  }

  it('the gaze follows the pointer, eased and within a few degrees', () => {
    const { diff } = twin((m) => m.setPointer({ x: 1, y: -1 }))
    expect(Math.abs(diff(9000 + FRAME).yaw)).toBeLessThan(0.01) // eased, not a jump
    const held = diff(11_000)
    expect(held.yaw).toBeGreaterThan(0.08)
    expect(held.yaw).toBeLessThan(0.14) // under 8 degrees
    expect(held.pitch).toBeLessThan(-0.04) // the pointer is above: it looks up
    expect(held.acted.idle.eyeX).toBeGreaterThan(0.02)
  })

  it('tanlash turns toward the selection (where the pointer was), then settles to a smaller turn while it holds', () => {
    const { diff, enter } = twin((m) => m.setPointer({ x: -1, y: 0 }))
    enter('tanlash', 10_500, 'row')
    const turned = Math.min(...Array.from({ length: 90 }, (_, i) => diff(10_500 + (i + 1) * FRAME).yaw))
    expect(turned).toBeLessThan(-0.25) // the pointer's turn and the selection's, toward the left
    const holding = diff(16_000).yaw
    expect(holding).toBeGreaterThan(turned + 0.08) // it settles back part of the way
    expect(holding).toBeLessThan(-0.1)
  })

  it('dalil_tayyor nods and leans toward the button; tanlash ending in kutish (an error or empty result) tilts "hmm"', () => {
    const lean = new MezonMotion()
    lean.enter('tanlash', 0, 'a')
    untilRest(lean, 0)
    lean.enter('dalil_tayyor', 10_000, 'a', { x: 1, y: 0.1 })
    const poses = run(lean, 10_000, 12_000)
    expect(Math.max(...poses.map((p) => p.lean))).toBeGreaterThan(0.05) // the nod
    const end = lean.advance(14_000)
    expect(end.idle.yaw).toBeGreaterThan(0.1) // turned toward the button, on its right
    expect(end.idle.roll).toBeLessThan(-0.03) // the top tipped toward it

    const hmm = new MezonMotion()
    hmm.enter('tanlash', 0, 'a')
    untilRest(hmm, 0)
    hmm.enter('kutish', 10_000)
    const rolls = run(hmm, 10_000, 11_200).map((p) => p.idle.roll)
    expect(Math.max(...rolls)).toBeGreaterThan(0.1)
    expect(Math.abs(hmm.advance(14_000).idle.roll)).toBeLessThan(0.04) // and back
  })

  it('blends every change of state: no pose value jumps between two frames', () => {
    const m = new MezonMotion()
    m.setPointer({ x: 0.6, y: 0.2 })
    const steps: [number, MezonState, unknown, { x: number; y: number } | null][] = [
      [0, 'kutish', undefined, null],
      [1200, 'tanlash', 'a', null],
      [2400, 'dalil_tayyor', 'a', { x: 1, y: 0 }],
      [3300, 'tanlash', 'b', null],
      [3900, 'kutish', undefined, null],
      [5200, 'dalil_tayyor', 'c', { x: -1, y: 0.5 }],
    ]
    let last: MezonPose | null = null
    let worst = 0
    for (let t = 0, i = 0; t < 9000; t += FRAME) {
      while (i < steps.length && steps[i]![0] <= t) {
        const [, state, key, toward] = steps[i++]!
        m.enter(state, t, key, toward)
      }
      const pose = m.advance(t)
      if (last) for (const k of ['yaw', 'pitch', 'roll', 'bob', 'shift'] as const) worst = Math.max(worst, Math.abs(pose.idle[k] - last.idle[k]))
      last = pose
    }
    expect(worst).toBeLessThan(0.05)
  })

  it('the still pose of each state is the rest pose the motion settles into', () => {
    const states: MezonState[] = ['kutish', 'tanlash', 'dalil_tayyor']
    for (const state of states) {
      const still = stillPose(state)
      expect(still.breath + still.blink + still.pulse + still.squash + still.lean + still.ring).toBe(0)
    }
    expect(stillPose('dalil_tayyor').mark).toBe(1)
    expect(stillPose('kutish').mark).toBe(0)
    expect(Object.values(stillPose('kutish').idle).every((v) => v === 0)).toBe(true) // the posters show no loop
  })
})
