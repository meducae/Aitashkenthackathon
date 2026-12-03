/** Selection logic of the enterprise series page (pure, so it is tested without rendering). */
import type { Episode, MatrixCell, MonitoringRule, SurveillanceSignal } from './types'

/**
 * The episode the page opens on: the one named in the URL, else the one whose window (from the day before it
 * started to its end) contains `date`, else the latest ongoing one, else the latest one.
 */
export function pickEpisode(episodes: readonly Episode[], key: string | null, date: string | null): Episode | undefined {
  if (key) {
    const byKey = episodes.find((e) => e.episode_key === key)
    if (byKey) return byKey
  }
  if (date) {
    const byDate = episodes.find((e) => e.start_date <= date && date <= e.end_date)
    if (byDate) return byDate
    const byWindow = episodes.find((e) => e.before_date <= date && date <= e.end_date)
    if (byWindow) return byWindow
  }
  const latest = [...episodes].sort((a, b) => b.end_date.localeCompare(a.end_date))
  return latest.find((e) => e.status === 'ongoing') ?? latest[0]
}

/** Observations from the day before the episode to its end: the evidence rows of the episode. */
export function evidencePoints(points: readonly MatrixCell[], episode: Episode): MatrixCell[] {
  return points.filter((p) => p.date >= episode.before_date && p.date <= episode.end_date)
}

/** Signals whose period overlaps the episode window. */
export function signalsForEpisode(signals: readonly SurveillanceSignal[], episode: Episode): SurveillanceSignal[] {
  return signals.filter((s) => s.start_date <= episode.end_date && s.end_date >= episode.before_date)
}

/** Rules that produced the episode: the rule versions it records. */
export function rulesForEpisode(rules: readonly MonitoringRule[], episode: Episode): MonitoringRule[] {
  return rules.filter((r) => r.version === episode.rule_version || `${r.rule_id}@${r.version}` === episode.rule_version)
}

/**
 * The visible window for the chart: the episode from its reference day to its last day, with context on both sides
 * (half its length, at least five trading days), clamped to the series. Without an episode: the whole series.
 */
export function zoomWindow(dates: readonly string[], episode: Pick<Episode, 'before_date' | 'end_date'> | undefined) {
  if (dates.length === 0) return undefined
  const all = { startValue: dates[0], endValue: dates[dates.length - 1] }
  if (!episode) return all
  // Dates are ascending ISO days; the ends need not be listed themselves (e.g. a day outside the trading calendar).
  const a = dates.findIndex((d) => d >= episode.before_date)
  const b = dates.findLastIndex((d) => d <= episode.end_date)
  if (a < 0 || b < 0 || b < a) return all
  const pad = Math.max(5, Math.ceil((b - a) / 2))
  return { startValue: dates[Math.max(0, a - pad)], endValue: dates[Math.min(dates.length - 1, b + pad)] }
}

/** The other bound of the reported range (directive 12 §3): minimum ↔ maximum. */
const PAIRED_BOUND: Record<string, string> = { range_max: 'range_min', range_min: 'range_max' }

/** The other bound of a price type, only when the dataset offers it; any other type has no pair. */
export function pairedPriceType(priceType: string | null, offered: readonly string[]): string | null {
  const other = priceType ? PAIRED_BOUND[priceType] : undefined
  return other && offered.includes(other) ? other : null
}

/** Bounds in reading order: the maximum first, then the minimum; any other type keeps its place after them. */
export function boundOrder(a: string, b: string): number {
  const rank = (t: string) => (t === 'range_max' ? 0 : t === 'range_min' ? 1 : 2)
  return rank(a) - rank(b)
}

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/

/**
 * The day the page is about: the link's date when it is a valid day, else the selected episode's last day, else the
 * series' last observation. A malformed date in the URL is ignored, never carried into the figures.
 */
export function focusDay(date: string | null, episode: Episode | undefined, points: readonly MatrixCell[]): string | undefined {
  if (date && ISO_DAY.test(date) && !Number.isNaN(Date.parse(date))) return date
  if (episode) return episode.end_date
  return points.findLast((p) => p.status === 'observed' && p.price != null)?.date
}

/**
 * A series' move on one day: its observation that day and the observation before it, which is the reference of the
 * server's `change_pct` for that point. Nothing is computed here; a day without an observation has no point.
 */
export function moveOn(points: readonly MatrixCell[], day: string): { point?: MatrixCell; previous?: MatrixCell } {
  const observed = points.filter((p) => p.status === 'observed' && p.price != null)
  const i = observed.findIndex((p) => p.date === day)
  if (i < 0) return { previous: observed.filter((p) => p.date < day).at(-1) }
  return { point: observed[i], previous: i > 0 ? observed[i - 1] : undefined }
}
