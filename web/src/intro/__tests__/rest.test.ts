import { createHash } from 'node:crypto'
import { describe, expect, it } from 'vitest'
import {
  DURATION,
  FIELD_LEVEL,
  REST_FIELD,
  REST_PERIOD,
  REST_SWAY,
  REST_SWEEP,
  sampleRest,
  sampleTimeline,
  type IntroFrame,
} from '../timeline'

/** Every frame of `/`'s sequence at 20 ms steps, with and without the illustrative sample, as one digest. */
function sequenceDigest(omit: readonly string[] = []) {
  const frames = []
  for (let i = 0; i <= Math.round(DURATION * 50); i++) {
    for (const f of [sampleTimeline(i / 50), sampleTimeline(i / 50, 1)]) {
      frames.push(Object.fromEntries(Object.entries(f).filter(([key]) => !omit.includes(key))))
    }
  }
  return createHash('sha256').update(JSON.stringify(frames)).digest('hex')
}

/** Frame fields added for the ASCII field behind the emblem (decision 57). */
const FIELD_KEYS = ['field', 'fieldTime'] as const

describe('the sequence on `/`', () => {
  it('keeps every value it had before the ASCII field: emblem, camera, light, overlays and timing unchanged', () => {
    // The pin from before decisions 55 and 57; only the new field keys are left out.
    expect(sequenceDigest(FIELD_KEYS)).toBe('94b64f2f59c32814a7c7f97ab15d672b57da73badb80c725ef92ab1facf19add')
  })

  it('is pinned whole, field included', () => {
    expect(sequenceDigest()).toBe('2fba3f14045788c0167883018f1f9fb28dea74ed8f2d45d13f2ab6fec37d66d3')
  })
})

describe('sampleRest', () => {
  const end = sampleTimeline(DURATION)
  const moving = ['keyAzimuth', 'envRotation', 'keyIntensity', 'yaw', 'pitch', 'field', 'fieldTime'] as const
  const deg = (rad: number) => (rad * 180) / Math.PI

  it('starts at the final frame exactly, so the rest continues from the sequence without a jump', () => {
    expect(sampleRest(0)).toEqual(end)
  })

  it('moves only the light, the sway and the field: size, place and every overlay stay as the sequence ends', () => {
    for (const s of [1, 4, REST_PERIOD / 2, 11.3, 100]) {
      const f = sampleRest(s)
      for (const key of Object.keys(end) as (keyof IntroFrame)[]) {
        if ((moving as readonly string[]).includes(key)) continue
        expect(f[key], `${key} at ${s}`).toEqual(end[key])
      }
    }
  })

  it('repeats the light and the sway every period once eased in', () => {
    for (const s of [REST_SWAY.easeIn, REST_SWAY.easeIn + 2.5, REST_SWAY.easeIn + 7]) {
      const a = sampleRest(s)
      const b = sampleRest(s + REST_PERIOD)
      for (const key of ['keyAzimuth', 'envRotation', 'keyIntensity', 'yaw', 'pitch'] as const) {
        expect(b[key], `${key} at ${s}`).toBeCloseTo(a[key], 10)
      }
    }
  })

  it('sways the emblem a few degrees, slowly, eased in from stillness', () => {
    let worstYaw = 0
    let worstPitch = 0
    let fastest = 0
    for (let i = 1; i <= REST_PERIOD * 2 * 30; i++) {
      const f = sampleRest(i / 30)
      const prev = sampleRest((i - 1) / 30)
      worstYaw = Math.max(worstYaw, Math.abs(deg(f.yaw - end.yaw)))
      worstPitch = Math.max(worstPitch, Math.abs(deg(f.pitch - end.pitch)))
      fastest = Math.max(fastest, Math.abs(deg(f.yaw - prev.yaw)) * 30)
    }
    expect(worstYaw).toBeLessThanOrEqual(REST_SWAY.yawDeg + 1e-9)
    expect(worstYaw).toBeGreaterThan(REST_SWAY.yawDeg * 0.95)
    expect(worstPitch).toBeLessThanOrEqual(REST_SWAY.pitchDeg + 1e-9)
    expect(fastest).toBeLessThan(3) // degrees a second
    expect(Math.abs(deg(sampleRest(0.2).yaw - end.yaw))).toBeLessThan(0.05) // still almost at rest
  })

  it('fades the ASCII field in from nothing and keeps the intro’s clock running at its quiet pace', () => {
    expect(sampleRest(0).field).toBe(0)
    expect(sampleRest(REST_FIELD.fadeIn / 2).field).toBeGreaterThan(0)
    expect(sampleRest(REST_FIELD.fadeIn).field).toBeCloseTo(REST_FIELD.level, 10)
    for (const s of [3, 20, 200]) expect(sampleRest(s).field).toBeCloseTo(REST_FIELD.level, 10)
    expect(REST_FIELD.level).toBeLessThan(FIELD_LEVEL.computational) // calmer than the intro's peak
    expect(sampleRest(0).fieldTime).toBe(end.fieldTime)
    expect(sampleRest(10).fieldTime - sampleRest(0).fieldTime).toBeCloseTo(10 * REST_FIELD.pace, 10)
  })

  it('carries the light out to the full sweep at half a period and back, smoothly', () => {
    const half = sampleRest(REST_PERIOD / 2)
    expect(half.keyAzimuth - end.keyAzimuth).toBeCloseTo((REST_SWEEP.keyAzimuthDeg * Math.PI) / 180, 10)
    expect(half.envRotation - end.envRotation).toBeCloseTo(REST_SWEEP.envRotation, 10)
    expect(half.keyIntensity - end.keyIntensity).toBeCloseTo(REST_SWEEP.keyIntensity, 10)
    // Slow: at its fastest the key light moves under 12 degrees a second (under 0.4 a frame at 30 fps).
    let worst = 0
    for (let i = 1; i <= REST_PERIOD * 30; i++) worst = Math.max(worst, Math.abs(sampleRest(i / 30).keyAzimuth - sampleRest((i - 1) / 30).keyAzimuth))
    expect((worst * 180 * 30) / Math.PI).toBeLessThan(12)
  })

  it('does not change the sequence frames it starts from', () => {
    const f = sampleRest(REST_PERIOD / 2)
    f.reveal.nav = -1
    expect(sampleTimeline(DURATION).reveal.nav).toBe(1)
    expect(sampleRest(0).reveal.nav).toBe(1)
  })
})
