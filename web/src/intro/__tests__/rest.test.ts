import { createHash } from 'node:crypto'
import { describe, expect, it } from 'vitest'
import { DURATION, REST_PERIOD, REST_SWEEP, sampleRest, sampleTimeline, type IntroFrame } from '../timeline'

/** Every frame of `/`'s sequence at 20 ms steps, with and without the illustrative sample, as one digest. */
function sequenceDigest() {
  const frames = []
  for (let i = 0; i <= Math.round(DURATION * 50); i++) {
    frames.push(sampleTimeline(i / 50), sampleTimeline(i / 50, 1))
  }
  return createHash('sha256').update(JSON.stringify(frames)).digest('hex')
}

describe('the sequence on `/`', () => {
  it('is byte-identical to the one before the sign-in page rest was added (decision 55)', () => {
    expect(sequenceDigest()).toBe('94b64f2f59c32814a7c7f97ab15d672b57da73badb80c725ef92ab1facf19add')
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
