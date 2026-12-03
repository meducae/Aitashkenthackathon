import { describe, expect, it } from 'vitest'
import { BREATH_MS, breathAt, CLEAR_MS, CLOUD_MS, MezonMotion, REST_POSE, stillPose, TURN_MS } from './motion'

const TAU = Math.PI * 2

describe('Mezon motion', () => {
  it('breathes once on arrival in kutish, then rests and draws nothing', () => {
    const m = new MezonMotion()
    m.enter('kutish', 0)
    expect(m.poseAt(BREATH_MS / 2).breath).toBeCloseTo(1)
    expect(m.busyAt(BREATH_MS / 2)).toBe(true)
    expect(m.busyAt(BREATH_MS)).toBe(false)
    expect(m.poseAt(BREATH_MS + 5000)).toEqual(REST_POSE)
    expect(breathAt(0)).toBe(0)
    expect(breathAt(BREATH_MS)).toBe(0)
  })

  it('turns the ring once on tanlash and ends at its rest place, with no further motion while held', () => {
    const m = new MezonMotion()
    m.enter('kutish', 0)
    m.enter('tanlash', 10_000)
    const mid = m.poseAt(10_000 + TURN_MS / 2).ring
    expect(mid).toBeGreaterThan(Math.PI * 0.9)
    expect(mid).toBeLessThan(Math.PI * 1.1)
    expect(m.busyAt(10_000 + TURN_MS)).toBe(false)
    expect(m.poseAt(10_000 + TURN_MS).ring).toBe(0)
    m.enter('tanlash', 20_000) // the same state and key: nothing
    expect(m.busyAt(20_001)).toBe(false)
  })

  it('turns once more for each new selection key in tanlash', () => {
    const m = new MezonMotion()
    m.enter('tanlash', 0, 'a')
    expect(m.busyAt(TURN_MS + 1)).toBe(false)
    m.enter('tanlash', 5000, 'a')
    expect(m.busyAt(5001)).toBe(false)
    m.enter('tanlash', 6000, 'b')
    expect(m.busyAt(6001)).toBe(true)
    expect(m.poseAt(6000 + TURN_MS / 2).ring).toBeGreaterThan(1)
  })

  it('carries an interrupted turn on to the next rest place instead of jumping back', () => {
    const m = new MezonMotion()
    m.enter('tanlash', 0, 'a')
    const at = TURN_MS * 0.75
    const before = m.poseAt(at).ring
    m.enter('tanlash', at, 'b')
    expect(m.poseAt(at).ring).toBeCloseTo(before % TAU)
    expect(m.poseAt(at + TURN_MS / 2).ring).toBeGreaterThan(before)
    expect(m.poseAt(at + TURN_MS).ring).toBe(0)
  })

  it('clears the lens in dalil_tayyor and smokes it again on leaving', () => {
    const m = new MezonMotion()
    m.enter('kutish', 0)
    m.enter('dalil_tayyor', 100)
    expect(m.poseAt(100).clarity).toBe(0)
    expect(m.poseAt(100 + CLEAR_MS).clarity).toBe(1)
    expect(m.busyAt(100 + BREATH_MS + CLEAR_MS)).toBe(false)
    expect(m.poseAt(10_000).clarity).toBe(1)
    m.enter('kutish', 20_000)
    expect(m.poseAt(20_000 + CLOUD_MS).clarity).toBe(0)
  })

  it('holds the final pose of each state for the still renderer', () => {
    expect(stillPose('kutish')).toEqual(REST_POSE)
    expect(stillPose('tanlash')).toEqual(REST_POSE)
    expect(stillPose('dalil_tayyor')).toEqual({ ...REST_POSE, clarity: 1 })
  })
})
