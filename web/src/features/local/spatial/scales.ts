/**
 * Colour classes of the map's scales (NARX-NAZORATI §13.3; decision 65). The sequential classes are `levelClasses`
 * (model.ts). Every change scale (the 3D map, the 2D change layer and its fallback) uses the same graded classes: zero
 * alone in the middle, then CHANGE_STEPS steps a side on a bound, so the size of a change reads and a small fall is
 * pale, never an alarm.
 */

/** Graded classes a side of zero. */
export const CHANGE_STEPS = 4
/** Classes of a diverging scale: CHANGE_STEPS a side and zero alone in the middle. */
export const DIVERGING_CLASSES = 2 * CHANGE_STEPS + 1

/**
 * A signed change's step: 0 for zero; otherwise ±ceil(|value| / bound × steps), at least 1 and at most `steps`. For four
 * steps the bins are (0, b/4], (b/4, b/2], (b/2, 3b/4] and (3b/4, b], and a value beyond the bound stays in the last
 * one. A non-zero value never reads as zero.
 */
export function changeStep(value: number, bound: number, steps = CHANGE_STEPS): number {
  if (value === 0 || !(bound > 0)) return 0
  const k = Math.min(steps, Math.max(1, Math.ceil((Math.abs(value) / bound) * steps - 1e-9)))
  return Math.sign(value) * k
}

/** The upper bound of each step a side, for a legend: bound × 1/steps … bound. */
export function stepBounds(bound: number, steps = CHANGE_STEPS): number[] {
  return Array.from({ length: steps }, (_, i) => (bound * (i + 1)) / steps)
}

/**
 * Diverging class (0 … DIVERGING_CLASSES − 1) of each signed value: the middle class for zero, then the graded steps on
 * ± `bound` (a series-wide domain when given, else the largest absolute value). Non-finite values get no class.
 */
export function divergingClasses(values: ReadonlyMap<string, number>, bound?: number | null): { classes: Map<string, number>; bound: number | null } {
  const nums = [...values.values()].filter(Number.isFinite)
  const largest = nums.length ? Math.max(...nums.map(Math.abs)) : 0
  const limit = bound ?? (largest > 0 ? largest : null)
  const classes = new Map<string, number>()
  for (const [k, v] of values) {
    if (!Number.isFinite(v)) continue
    classes.set(k, CHANGE_STEPS + (limit ? changeStep(v, limit) : 0))
  }
  return { classes, bound: limit }
}
