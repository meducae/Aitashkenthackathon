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
