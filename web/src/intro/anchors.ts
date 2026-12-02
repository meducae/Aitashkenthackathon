/**
 * Feature anchors on the emblem, in emblem image coordinates (0..1, y down), measured on the
 * rasterised source SVG. The HUD projects them through the live 3D transform every frame,
 * so markers stay attached to the emblem as it rotates.
 *
 * Codes are abstract identifiers. Coordinates shown next to them are the anchor's real,
 * live screen position (normalised), not data.
 */
export interface AnchorDef {
  id: number
  code: string
  x: number
  y: number
  /** Draw a text label (only a subset, to keep the frame quiet). */
  label: boolean
}

export const ANCHORS: readonly AnchorDef[] = [
  { id: 0, code: 'OBS-0107', x: 0.498, y: 0.085, label: true }, // crescent and star
  { id: 1, code: 'OBS-0412', x: 0.542, y: 0.437, label: true }, // Humo bird's head
  { id: 2, code: 'OBS-0233', x: 0.427, y: 0.383, label: false }, // sun disc
  { id: 3, code: 'OBS-0861', x: 0.27, y: 0.176, label: true }, // cotton, upper left
  { id: 4, code: 'OBS-0590', x: 0.136, y: 0.617, label: false }, // cotton, lower left
  { id: 5, code: 'OBS-0318', x: 0.758, y: 0.21, label: true }, // wheat, upper right
  { id: 6, code: 'OBS-0744', x: 0.873, y: 0.574, label: true }, // wheat, lower right
  { id: 7, code: 'OBS-0925', x: 0.498, y: 0.912, label: true }, // O'ZBEKISTON lettering
  { id: 8, code: 'OBS-0176', x: 0.184, y: 0.43, label: false }, // left wing
  { id: 9, code: 'OBS-0657', x: 0.816, y: 0.43, label: false }, // right wing
  { id: 10, code: 'OBS-0349', x: 0.408, y: 0.546, label: false }, // valley and river
  { id: 11, code: 'OBS-0538', x: 0.498, y: 0.716, label: false }, // bird's body
]

/** The three anchors flagged together as one synchronised pattern in stage 04 (left wreath). */
export const CLUSTER = [3, 10, 4] as const

/** Constellation edges: each anchor linked to its two nearest neighbours (deduplicated). */
export const EDGES: readonly (readonly [number, number])[] = (() => {
  const set = new Set<string>()
  const out: [number, number][] = []
  for (const a of ANCHORS) {
    const near = ANCHORS.filter((b) => b.id !== a.id)
      .map((b) => ({ b, d: Math.hypot(a.x - b.x, a.y - b.y) }))
      .sort((p, q) => p.d - q.d)
      .slice(0, 2)
    for (const { b } of near) {
      const key = a.id < b.id ? `${a.id}-${b.id}` : `${b.id}-${a.id}`
      if (!set.has(key)) {
        set.add(key)
        out.push([Math.min(a.id, b.id), Math.max(a.id, b.id)])
      }
    }
  }
  return out
})()
