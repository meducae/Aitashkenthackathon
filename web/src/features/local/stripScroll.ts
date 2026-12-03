/**
 * The date strip's horizontal scroll. With many observed weeks the track overflows (nine weeks at 1440 px), and the
 * checked week must stay in view without scrolling the page: only the track moves, by the least amount.
 */

/**
 * The track's `scrollLeft` that shows a stop whole, moving as little as possible. A stop wider than the track shows
 * from its start. Positions are in the track's own coordinates (the stop's `offsetLeft` inside the positioned track).
 */
export function revealScrollLeft(scrollLeft: number, trackWidth: number, stopLeft: number, stopWidth: number): number {
  if (stopLeft < scrollLeft) return stopLeft
  if (stopLeft + stopWidth > scrollLeft + trackWidth) return Math.min(stopLeft, stopLeft + stopWidth - trackWidth)
  return scrollLeft
}
