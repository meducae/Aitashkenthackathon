/**
 * Width-aware x-axis labels. A chart reports its width to its option builder (Chart passes a ChartSize as the third
 * argument of `build`); a builder asks for about one date label per LABEL_SLOT_PX of width, so a 390 px phone or a
 * narrow inspector gets 3 labels and a wide panel up to 8, instead of overlapping dates. Ticks stay on the data.
 */
export interface ChartSize {
  /** The chart container's width in CSS pixels (0 before the first layout). */
  width: number
  /** How many x-axis labels fit side by side: labelSlotsFor(width). */
  labelSlots: number
}

/** Half a "dd.mm.yyyy" label: the right margin a time axis keeps so its last date label is never clipped. */
export const DATE_LABEL_HALF = 36

/** About one "dd.mm.yyyy" label (≈ 62 px at 12 px type) and its gap. */
export const LABEL_SLOT_PX = 88

/** Labels that fit in `width` px after the axis margins (48 px), from 2 to 8; 4 before the width is known. */
export function labelSlotsFor(width: number): number {
  if (!Number.isFinite(width) || width <= 0) return 4
  return Math.max(2, Math.min(8, Math.floor((width - 48) / LABEL_SLOT_PX)))
}

/**
 * ECharts settings for an x axis with `count` points on `slots` labels: a time axis aims for that many intervals
 * (splitNumber), a category axis labels every k-th point; edge labels align inward so the last date is never cut, and
 * hideOverlap drops any label that would still collide.
 */
export function xAxisLabelDensity(type: 'time' | 'category' | 'value', count: number, slots: number) {
  const label = { hideOverlap: true, alignMinLabel: 'left' as const, alignMaxLabel: 'right' as const }
  if (type === 'time') return { splitNumber: slots, axisLabel: label }
  if (type === 'category') return { axisLabel: { ...label, interval: Math.max(0, Math.ceil(count / Math.max(1, slots)) - 1) } }
  return { splitNumber: slots, axisLabel: label }
}
