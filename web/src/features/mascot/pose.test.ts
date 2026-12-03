import { describe, expect, it } from 'vitest'
import { POSE_KEYS, POSES, SPRINGS, stepSpring } from './pose'
import { MASCOT_STATES } from './stateMachine'

// Ported from KUBI's pose.test.ts (UZEX-final): the pose table's rules and the spring integrator's guarantees.
describe('pose table', () => {
  it('every state names every value', () => {
    for (const state of MASCOT_STATES) expect(Object.keys(POSES[state]).sort()).toEqual([...POSE_KEYS].sort())
  })

  it('each state is a distinct pose', () => {
    const signatures = MASCOT_STATES.map((s) => JSON.stringify(POSES[s]))
    expect(new Set(signatures).size).toBe(MASCOT_STATES.length)
  })

  it('amber belongs to the warning state and the error tint to error, nowhere else', () => {
    for (const state of MASCOT_STATES) {
      expect(POSES[state].amber).toBe(state === 'warning' ? 1 : 0)
      expect(POSES[state].alarm).toBe(state === 'error' ? 1 : 0)
    }
  })

  it('only presenting holds out the slate, and only thinking scans', () => {
    for (const state of MASCOT_STATES) {
      expect(POSES[state].slate > 0).toBe(state === 'presenting')
      expect(POSES[state].armRaise > 0).toBe(state === 'presenting')
      expect(POSES[state].scan > 0).toBe(state === 'thinking')
    }
  })

  it('motion stays subtle: head turns and tilts are small, the warning tilt is measured', () => {
    for (const state of MASCOT_STATES) {
      const p = POSES[state]
      expect(Math.abs(p.headYaw)).toBeLessThanOrEqual(0.35)
      expect(Math.abs(p.headPitch)).toBeLessThanOrEqual(0.25)
      expect(Math.abs(p.headRoll)).toBeLessThanOrEqual(0.1)
      expect(Math.abs(p.lean)).toBeLessThanOrEqual(0.06)
    }
  })

  it('a spring exists for every value', () => {
    expect(Object.keys(SPRINGS).sort()).toEqual([...POSE_KEYS].sort())
  })
})

describe('stepSpring', () => {
  const spec = SPRINGS.headYaw

  it('reaches its target', () => {
    let [x, v] = [0, 0]
    for (let i = 0; i < 300; i += 1) [x, v] = stepSpring(x, v, 1, spec, 1 / 60)
    expect(x).toBeCloseTo(1, 4)
    expect(Math.abs(v)).toBeLessThan(1e-3)
  })

  it('stays stable with a huge time step', () => {
    const [x, v] = stepSpring(0, 0, 1, SPRINGS.visorWidth, 5)
    expect(Number.isFinite(x) && Number.isFinite(v)).toBe(true)
    expect(x).toBeCloseTo(1, 3)
  })

  it('moves continuously: retargeting mid-flight causes no jump', () => {
    let [x, v] = [0, 0]
    for (let i = 0; i < 10; i += 1) [x, v] = stepSpring(x, v, 1, spec, 1 / 60)
    const before = x
    ;[x, v] = stepSpring(x, v, -1, spec, 1 / 60)
    expect(Math.abs(x - before)).toBeLessThan(0.05)
  })

  it('is a no-op with no elapsed time', () => {
    expect(stepSpring(0.3, 0.2, 1, spec, 0)).toEqual([0.3, 0.2])
  })
})
