/**
 * Mezon's shape (decision 74, the user's order of 4 Dec: it must read as this project's price-screening instrument).
 * Shared by the model's build script (scripts/build-mezon.mjs imports this file; Node strips the types) and by the
 * motion, so the focus points look exactly where the trace is. Model units: the body is 1.24 wide; +Z faces the viewer.
 */

/** The body: half extents and the squareness exponent of the superellipsoid. */
export const BODY = { a: 0.62, b: 0.5, c: 0.42, p: 2.8 } as const

/** The smoked visor on the front: centre, half extents, squareness, gap above the body, the dome's rise, the rim's sink. */
export const VISOR = { cy: 0.02, w: 0.44, h: 0.27, q: 4, gap: 0.026, rise: 0.05, sink: 0.03 } as const

/** The two focus points in the visor's upper half: x offset, height, radius and their flattening along Z. */
export const EYES = { x: 0.15, y: 0.1, r: 0.05, flat: 0.55 } as const

/**
 * The price trace behind the glass, in the visor's lower half: a quiet series, then one sudden step up (the kind of
 * move a signal flags), then a plateau. A drawn line, never a figure: no text or numbers in the model.
 */
export const TRACE: readonly (readonly [number, number])[] = [
  [-0.34, -0.125],
  [-0.26, -0.113],
  [-0.18, -0.128],
  [-0.1, -0.115],
  [-0.02, -0.126],
  [0.055, -0.118],
  [0.085, -0.03],
  [0.16, -0.042],
  [0.24, -0.032],
  [0.34, -0.046],
]
export const TRACE_TUBE = 0.016

/** Where the trace resolves in Dalil tayyor: one bright point at the top of the step (the evidence found). */
export const MARK = { x: 0.085, y: -0.03, r: 0.044 } as const

/** The cobalt half-ring with its measuring scale ("Mezon" is a measure): ticks along the arc, the middle one longer. */
export const RING = { radius: 0.7, tube: 0.056, z: 0.06, ticks: 9, tick: 0.075, major: 0.13, tickWidth: 0.03 } as const

/** The body's front surface depth at (x, y), or 0 outside its outline. */
export function bodyFront(x: number, y: number): number {
  const rest = 1 - Math.abs(x / BODY.a) ** BODY.p - Math.abs(y / BODY.b) ** BODY.p
  return rest <= 0 ? 0 : BODY.c * rest ** (1 / BODY.p)
}

/** The trace's height at x (linear between its points, held at the ends). */
export function traceY(x: number): number {
  const first = TRACE[0]!
  const last = TRACE[TRACE.length - 1]!
  if (x <= first[0]) return first[1]
  if (x >= last[0]) return last[1]
  for (let i = 1; i < TRACE.length; i++) {
    const [x1, y1] = TRACE[i]!
    const [x0, y0] = TRACE[i - 1]!
    if (x <= x1) return y0 + ((y1 - y0) * (x - x0)) / (x1 - x0)
  }
  return last[1]
}
