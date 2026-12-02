import { describe, expect, it } from 'vitest'
import { ANCHORS, CLUSTER, EDGES } from '../anchors'

describe('anchors', () => {
  it('are inside the emblem image and uniquely identified', () => {
    ANCHORS.forEach((a, i) => {
      expect(a.id).toBe(i)
      expect(a.x).toBeGreaterThan(0)
      expect(a.x).toBeLessThan(1)
      expect(a.y).toBeGreaterThan(0)
      expect(a.y).toBeLessThan(1)
    })
    expect(new Set(ANCHORS.map((a) => a.code)).size).toBe(ANCHORS.length)
  })

  it('flag a cluster of three distinct anchors', () => {
    expect(new Set(CLUSTER).size).toBe(3)
    for (const id of CLUSTER) expect(ANCHORS[id]).toBeDefined()
  })

  it('link every anchor without self-loops or duplicates', () => {
    const keys = EDGES.map(([a, b]) => `${a}-${b}`)
    expect(new Set(keys).size).toBe(EDGES.length)
    for (const [a, b] of EDGES) expect(a).toBeLessThan(b)
    const linked = new Set(EDGES.flat())
    expect(linked.size).toBe(ANCHORS.length)
  })
})
