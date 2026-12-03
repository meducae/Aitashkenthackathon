import { describe, expect, it } from 'vitest'
import { ACTIVE_FRAME_MS, IDLE_FRAME_MS, MascotController, type Frame } from './controller'
import { POSE_KEYS, POSES } from './pose'
import { MASCOT_STATES, type MascotState } from './stateMachine'

const run = (c: MascotController, state: MascotState, seconds: number, dt = 1 / 30): Frame => {
  let f = c.frame
  for (let t = 0; t < seconds; t += dt) f = c.step(dt, state)
  return f
}

describe('stability', () => {
  it('never produces NaN through any sequence of states, with long frames', () => {
    const c = new MascotController({ reducedMotion: false })
    for (const dt of [1 / 60, 0.25, 3, 0, 1 / 30]) {
      for (const state of MASCOT_STATES) {
        const f = c.step(dt, state)
        for (const value of Object.values(f)) expect(Number.isFinite(value)).toBe(true)
      }
    }
  })

  it('interrupting a state never makes a value jump between frames', () => {
    const c = new MascotController({ reducedMotion: false })
    run(c, 'thinking', 0.4)
    let previous = { ...c.frame }
    for (const state of ['presenting', 'error', 'warning', 'thinking', 'idle'] as const) {
      for (let i = 0; i < 12; i += 1) {
        const f = { ...c.step(1 / 30, state) }
        for (const key of POSE_KEYS) expect(Math.abs(f[key] - previous[key])).toBeLessThan(0.35)
        previous = f
      }
    }
  })

  it('every state settles to its pose', () => {
    for (const state of MASCOT_STATES.filter((s) => s !== 'idle')) {
      const c = new MascotController({ reducedMotion: false })
      const f = run(c, state, 6)
      for (const key of POSE_KEYS) expect(f[key]).toBeCloseTo(POSES[state][key], 2)
      expect(c.settled()).toBe(true)
    }
  })
})

describe('state signatures', () => {
  it('thinking sweeps the scan along the visor and spins the ring faster than rest', () => {
    const c = new MascotController({ reducedMotion: false })
    run(c, 'thinking', 2)
    const positions = new Set<number>()
    let angle = c.frame.ringAngle
    let travelled = 0
    for (let i = 0; i < 60; i += 1) {
      const f = c.step(1 / 30, 'thinking')
      positions.add(Math.round(f.scanAt * 10))
      travelled += (f.ringAngle - angle + Math.PI * 2) % (Math.PI * 2)
      angle = f.ringAngle
    }
    expect(positions.size).toBeGreaterThan(8)
    expect(travelled).toBeGreaterThan(2 * 1.2) // about ringSpeed × 2 s
  })

  it('idle glances follow a fixed pattern, so the same moment always looks the same', () => {
    const a = new MascotController({ reducedMotion: false })
    const b = new MascotController({ reducedMotion: false })
    const yaws = (c: MascotController) => Array.from({ length: 400 }, () => c.step(1 / 30, 'idle').headYaw)
    const first = yaws(a)
    expect(first).toEqual(yaws(b))
    expect(Math.max(...first) - Math.min(...first)).toBeGreaterThan(0.1)
  })

  it('the float moves the body gently around its hover height', () => {
    const c = new MascotController({ reducedMotion: false })
    const ys = Array.from({ length: 300 }, () => c.step(1 / 30, 'idle').y)
    expect(Math.max(...ys) - Math.min(...ys)).toBeGreaterThan(0.03)
    expect(Math.max(...ys.map(Math.abs))).toBeLessThanOrEqual(POSES.idle.breathe + 1e-9)
  })
})

describe('frame budget', () => {
  it('active states ask for at most 30 frames a second, rest for 20', () => {
    const c = new MascotController({ reducedMotion: false })
    c.step(1 / 30, 'thinking')
    expect(c.nextFrameDelay()).toBe(ACTIVE_FRAME_MS)
    run(c, 'idle', 8)
    expect(c.nextFrameDelay()).toBe(IDLE_FRAME_MS)
    expect(ACTIVE_FRAME_MS).toBeGreaterThanOrEqual(33)
  })

  it('under reduced motion the pose is reached at once and the loop asks for no more frames', () => {
    const c = new MascotController({ reducedMotion: true })
    const f = c.step(1 / 30, 'presenting')
    for (const key of POSE_KEYS) expect(f[key]).toBe(POSES.presenting[key])
    expect(f.y).toBe(POSES.presenting.hover)
    expect(f.scanAt).toBe(0)
    expect(c.nextFrameDelay()).toBeNull()
  })
})
