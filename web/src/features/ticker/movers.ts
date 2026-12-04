/** The top movers' ranking (directive 11 §9): the server computes every change (decision 66); this only orders them. */
import { latestChange } from './api'
import type { MarketWatchChange, MarketWatchRow } from './types'

export interface Mover {
  row: MarketWatchRow
  change: MarketWatchChange
  pct: number
}

/** The window every ranked change shares: its first and last observation dates. */
export interface MoverWindow {
  from: string | null
  to: string
}

export interface MoverRanking {
  rises: Mover[]
  falls: Mover[]
  /** The one window the ranked changes share; null when nothing ranks. */
  window: MoverWindow | null
  /** Rows with a comparable change over another window: left out, never ranked beside this one (narx06 W2). */
  leftOut: number
}

/**
 * The `count` largest rises and falls among rows with a comparable latest change, all measured over one window. Rows'
 * latest changes span different windows (a weekly series 16.11–23.11, a contract 11.11–02.12 across missing days); a
 * ranking only compares like with like, so it keeps the window most rows share (ties: the latest end, then the latest
 * start) and states it, and counts the rest as left out. Non-comparable and stale rows never rank.
 */
export function rankMovers(rows: readonly MarketWatchRow[], count = 3): MoverRanking {
  const movers: Mover[] = []
  for (const row of rows) {
    if (row.coverage.stale) continue // a product no longer quoted is not a current mover (data's live check)
    const change = latestChange(row)
    if (!change || !change.comparable || change.pct_change == null) continue
    movers.push({ row, change, pct: change.pct_change })
  }
  const windows = new Map<string, { window: MoverWindow; movers: Mover[] }>()
  for (const m of movers) {
    const key = `${m.change.from_period ?? ''}|${m.change.to_period}`
    const entry = windows.get(key) ?? { window: { from: m.change.from_period ?? null, to: m.change.to_period }, movers: [] }
    entry.movers.push(m)
    windows.set(key, entry)
  }
  const chosen = [...windows.values()].sort(
    (a, b) =>
      b.movers.length - a.movers.length ||
      b.window.to.localeCompare(a.window.to) ||
      (b.window.from ?? '').localeCompare(a.window.from ?? ''),
  )[0]
  const shared = chosen?.movers ?? []
  return {
    rises: shared.filter((m) => m.pct >= 0.005).sort((a, b) => b.pct - a.pct).slice(0, count),
    falls: shared.filter((m) => m.pct <= -0.005).sort((a, b) => a.pct - b.pct).slice(0, count),
    window: chosen?.window ?? null,
    leftOut: movers.length - shared.length,
  }
}
