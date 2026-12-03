/**
 * Colour classes of the map's scales (NARX-NAZORATI §13.3). The sequential classes are `levelClasses` (model.ts).
 */
import { LEVEL_CLASSES } from '../model'

/**
 * Diverging class (0 … LEVEL_CLASSES − 1) of each signed value: zero in the middle class, ± `bound` (the largest
 * absolute value when none is given) at the ends. A non-zero value never takes the middle class, so its sign always
 * picks the side.
 */
export function divergingClasses(values: ReadonlyMap<string, number>, bound?: number | null): { classes: Map<string, number>; bound: number | null } {
  const nums = [...values.values()].filter(Number.isFinite)
  const middle = Math.floor(LEVEL_CLASSES / 2)
  const limit = bound ?? (nums.length ? Math.max(...nums.map(Math.abs)) : null)
  const classes = new Map<string, number>()
  for (const [k, v] of values) {
    if (!Number.isFinite(v)) continue
    const step = v === 0 || !limit ? 0 : Math.sign(v) * Math.max(1, Math.round((Math.abs(v) / limit) * middle))
    classes.set(k, Math.max(0, Math.min(LEVEL_CLASSES - 1, middle + step)))
  }
  return { classes, bound: limit }
}
