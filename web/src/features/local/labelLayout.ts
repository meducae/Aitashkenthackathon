/**
 * Which district labels show in full and which shrink to a dot, so that no two full labels overlap and none is cut at
 * the frame's edge (A–H check H: at 390 px the central labels covered each other). Pure: the map measures, this decides.
 * The selected label always shows in full; then larger districts first, so the small central ones give way. A dot
 * stays a focusable button with the full accessible name and shows in full on hover or focus; the table below the
 * map is the complete, accessible list.
 */
export interface Box {
  left: number
  top: number
  right: number
  bottom: number
}

export interface LabelBox extends Box {
  id: string
  /** Larger first (the district's area). */
  priority: number
}

/** Space kept between two full labels, in CSS pixels. */
export const LABEL_GAP = 2

function overlaps(a: Box, b: Box, gap: number): boolean {
  return a.left < b.right + gap && b.left < a.right + gap && a.top < b.bottom + gap && b.top < a.bottom + gap
}

function within(box: Box, frame: Box): boolean {
  return box.left >= frame.left && box.top >= frame.top && box.right <= frame.right && box.bottom <= frame.bottom
}

/** The ids of the labels to show as dots. */
export function collapsedLabels(boxes: readonly LabelBox[], frame: Box | null, selected: string | null, gap = LABEL_GAP): Set<string> {
  const order = [...boxes].sort(
    (a, b) => Number(b.id === selected) - Number(a.id === selected) || b.priority - a.priority || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0),
  )
  const full: Box[] = []
  const dots = new Set<string>()
  for (const box of order) {
    if (box.id === selected || ((!frame || within(box, frame)) && !full.some((kept) => overlaps(box, kept, gap)))) full.push(box)
    else dots.add(box.id)
  }
  return dots
}
