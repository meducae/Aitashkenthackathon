import { createHash } from 'node:crypto'
import { describe, expect, it } from 'vitest'
import { DURATION, REST_PERIOD, REST_SWEEP, sampleRest, sampleTimeline, type IntroFrame } from '../timeline'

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
  const moving = ['keyAzimuth', 'envRotation', 'keyIntensity'] as const

  it('starts at the final frame exactly, so the rest continues from the sequence without a jump', () => {
    expect(sampleRest(0)).toEqual(end)
    expect(sampleRest(REST_PERIOD)).toEqual(sampleRest(0))
  })

  it('moves only the light: pose, size, place and every overlay stay as the sequence ends', () => {
    for (const s of [1, 4, REST_PERIOD / 2, 11.3, 100]) {
      const f = sampleRest(s)
      for (const key of Object.keys(end) as (keyof IntroFrame)[]) {
        if ((moving as readonly string[]).includes(key)) continue
        expect(f[key], `${key} at ${s}`).toEqual(end[key])
      }
    }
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
