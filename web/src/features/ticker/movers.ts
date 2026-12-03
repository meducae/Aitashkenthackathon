/** The top movers' ranking (directive 11 §9): the server computes every change (decision 66); this only orders them. */
import { latestChange } from './api'
import type { MarketWatchChange, MarketWatchRow } from './types'

export interface Mover {
  row: MarketWatchRow
  change: MarketWatchChange
  pct: number
}

/** The `count` largest rises and falls among rows with a comparable latest change (non-comparable rows never rank). */
export function rankMovers(rows: readonly MarketWatchRow[], count = 3): { rises: Mover[]; falls: Mover[] } {
  const movers: Mover[] = []
  for (const row of rows) {
    if (row.coverage.stale) continue // a product no longer quoted is not a current mover (data's live check)
    const change = latestChange(row)
    if (!change || !change.comparable || change.pct_change == null) continue
    movers.push({ row, change, pct: change.pct_change })
  }
  return {
    rises: movers.filter((m) => m.pct >= 0.005).sort((a, b) => b.pct - a.pct).slice(0, count),
    falls: movers.filter((m) => m.pct <= -0.005).sort((a, b) => a.pct - b.pct).slice(0, count),
  }
}
