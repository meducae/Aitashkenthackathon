import { describe, expect, it } from 'vitest'
import { DURATION, EDGE_1, EDGE_2, GLITCHES, LEDGER_ROWS, PHASE, REVEAL_ITEMS, SAMPLE_PANELS, STAGES, sampleTimeline, yawDeg, type IntroFrame } from '../timeline'

const STEP = 1 / 480
const samples = Array.from({ length: Math.round(DURATION / STEP) + 1 }, (_, i) => sampleTimeline(i * STEP))

describe('timeline', () => {
  it('lasts long enough to show the product, and stays under 8 seconds', () => {
    expect(DURATION).toBeGreaterThanOrEqual(6.5)
    expect(DURATION).toBeLessThanOrEqual(8)
  })

  it('rotates in one direction only (no back-and-forth wobble)', () => {
    for (let i = 1; i < samples.length; i++) expect(samples[i].yaw).toBeGreaterThanOrEqual(samples[i - 1].yaw - 1e-9)
  })

  it('places representation changes exactly at the edge-on moments', () => {
    expect(yawDeg(EDGE_1)).toBeCloseTo(90, 3)
    expect(yawDeg(EDGE_2)).toBeCloseTo(270, 3)
    // Glyphs appear around edge-on 1, heat starts at edge-on 2.
    expect(sampleTimeline(EDGE_1 - 0.04).asciiIn).toBe(0)
    expect(sampleTimeline(EDGE_1 + 0.1).asciiIn).toBeGreaterThan(1)
    expect(sampleTimeline(EDGE_2 - 1e-4).thermal).toBe(0)
    expect(sampleTimeline(EDGE_2 + 1e-4).thermal).toBe(1)
  })

  it('orders the phases', () => {
    const order = [0, PHASE.edge1, PHASE.ledgerStart, PHASE.ledgerEnd, PHASE.scanStart, PHASE.scanEnd, PHASE.edge2, PHASE.detect, PHASE.chartStart, PHASE.chartEnd, PHASE.resolve, PHASE.cardStart, PHASE.travelStart, PHASE.travelEnd, DURATION]
    for (let i = 1; i < order.length; i++) expect(order[i]).toBeGreaterThan(order[i - 1])
    for (let i = 1; i < STAGES.length; i++) expect(STAGES[i].start).toBeGreaterThan(STAGES[i - 1].start)
  })

  it('is continuous apart from the deliberate cut at edge-on 2', () => {
    const fields: (keyof IntroFrame)[] = ['yaw', 'pitch', 'roll', 'zoom', 'travel', 'envRotation', 'envIntensity', 'keyIntensity', 'keyAzimuth', 'asciiIn', 'hudFrame', 'hudAnchors', 'hudNetwork', 'hudCluster', 'hudFinal', 'ledger', 'ledgerFlag', 'chart', 'chartDraw', 'card']
    for (let i = 1; i < samples.length; i++) {
      for (const f of fields) {
        const d = Math.abs((samples[i][f] as number) - (samples[i - 1][f] as number))
        expect(d, `${f} at t=${samples[i].t.toFixed(4)}`).toBeLessThan(0.08)
      }
      for (const item of REVEAL_ITEMS) expect(Math.abs(samples[i].reveal[item.key] - samples[i - 1].reveal[item.key])).toBeLessThan(0.02)
    }
  })

  it('keeps the hero hidden until the reveal and fully revealed at the end', () => {
    const before = sampleTimeline(PHASE.revealStart - 0.01)
    for (const item of REVEAL_ITEMS) expect(before.reveal[item.key]).toBe(0)
    const end = sampleTimeline(DURATION)
    for (const item of REVEAL_ITEMS) {
      expect(item.start + item.length).toBeLessThanOrEqual(DURATION)
      expect(end.reveal[item.key]).toBe(1)
    }
  })

  it('ends at rest in the hero, facing the viewer', () => {
    const end = sampleTimeline(DURATION)
    expect(end.done).toBe(true)
    expect(sampleTimeline(DURATION - 0.001).done).toBe(false)
    expect(end.travel).toBe(1)
    expect(end.stage).toBe(STAGES.length - 1)
    for (const f of ['thermal', 'glitch', 'hudAnchors', 'hudFrame', 'scanIntensity', 'ledger', 'chart', 'card'] as const) expect(end[f]).toBe(0)
    // No frame around the emblem at rest (directive 05): neither the final brackets nor the stage corners.
    expect(end.hudFinal).toBe(0)
    expect(end.hudFrame).toBe(0)
    for (const f of samples) expect(f.hudFinal).toBe(0)
    expect(Math.cos(end.yaw)).toBeGreaterThan(Math.cos((20 * Math.PI) / 180))
  })

  it('glitches at every change of state, and only there', () => {
    for (const g of GLITCHES) {
      expect(g.at - g.pre).toBeGreaterThan(0)
      expect(g.at + g.post).toBeLessThan(DURATION)
    }
    expect(GLITCHES.some((g) => Math.abs(g.at - EDGE_1) < 1e-9)).toBe(true)
    expect(GLITCHES.some((g) => Math.abs(g.at - EDGE_2) < 1e-9)).toBe(true)
    expect(sampleTimeline(EDGE_1).glitch).toBeGreaterThan(0.3)
    expect(sampleTimeline(EDGE_2).glitch).toBeGreaterThan(0.3)
    const detect = sampleTimeline(PHASE.detect)
    expect(detect.glitch).toBeGreaterThan(0.3)
    expect(detect.glitchLocal).toBe(1) // confined to the flagged pattern
    for (const t of [0.5, 2.2, 3.1, 4.6, 6.2]) expect(sampleTimeline(t).glitch, `t=${t}`).toBe(0)
    // Glitch covers well under a fifth of the sequence.
    const glitched = samples.filter((f) => f.glitch > 0).length / samples.length
    expect(glitched).toBeLessThan(0.2)
  })

  it('tells the product story in order when the sample panels are shown: ledger, checks, flag, chart, card', () => {
    const shown = (t: number) => sampleTimeline(t, 1)
    expect(shown(PHASE.ledgerEnd).ledgerRows).toBe(LEDGER_ROWS)
    expect(shown(PHASE.scanStart).ledgerChecked).toBe(0)
    expect(shown(PHASE.scanEnd).ledgerChecked).toBe(LEDGER_ROWS)
    expect(shown(PHASE.detect - 0.01).ledgerFlag).toBe(0)
    expect(shown(PHASE.chartEnd).chartDraw).toBe(1)
    expect(shown(PHASE.chartEnd).chart).toBe(1)
    expect(shown(PHASE.travelStart).card).toBe(1)
    expect(shown(PHASE.travelStart).chart).toBe(0)
  })

  it('hides the NAMUNA sample by default (panels, caption, seller figures) and changes nothing else in the frame', () => {
    expect(SAMPLE_PANELS).toBe(0)
    for (const f of samples) {
      expect([f.ledger, f.chart, f.card, f.sample]).toEqual([0, 0, 0, 0])
      const shown = sampleTimeline(f.t, 1)
      expect(shown.sample).toBe(1)
      expect({ ...f, ledger: shown.ledger, chart: shown.chart, card: shown.card, sample: 1 }).toEqual(shown)
    }
  })

  it('opens dark and clamps out-of-range times', () => {
    expect(sampleTimeline(0).envIntensity).toBe(0)
    expect(sampleTimeline(-5)).toEqual(sampleTimeline(0))
    expect(sampleTimeline(99)).toEqual(sampleTimeline(DURATION))
  })
})
