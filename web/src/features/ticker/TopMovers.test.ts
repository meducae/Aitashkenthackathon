import { describe, expect, it } from 'vitest'
import { changeText } from './api'
import { rankMovers } from './movers'
import type { MarketWatchRow } from './types'

function row(id: string, pct: number | null, comparable = true): MarketWatchRow {
  return {
    row_id: id,
    product_label: id,
    coverage: { stale: id.startsWith('stale') },
    changes: [
      { interval: 'previous', basis: 'week', to_period: '2026-11-25', from_period: '2026-11-18', comparable, pct_change: pct, entities: 1 },
    ],
  } as unknown as MarketWatchRow
}

describe('rankMovers', () => {
  it('ranks the largest comparable rises and falls, never mixing signs', () => {
    const rows = [row('a', 5), row('b', -2), row('c', 12), row('d', -9), row('e', 0), row('f', 1), row('g', 3)]
    const { rises, falls } = rankMovers(rows)
    expect(rises.map((m) => m.row.row_id)).toEqual(['c', 'a', 'g'])
    expect(falls.map((m) => m.row.row_id)).toEqual(['d', 'b'])
  })

  it('ranks only changes over one shared window, states it, and counts the rows over another window (narx06 W2)', () => {
    const over = (id: string, pct: number, from: string, to: string) => {
      const r = row(id, pct)
      r.changes = [{ ...r.changes[0], from_period: from, to_period: to }]
      return r
    }
    // Three weekly rows share 18.11–25.11; two contracts moved over their own windows, one across missing days.
    const rows = [row('a', 2), row('b', -1.5), row('c', 4), over('lot', -20.47, '2026-11-11', '2026-12-02'), over('k', 5.63, '2026-11-13', '2026-11-30')]
    const ranked = rankMovers(rows)
    expect(ranked.window).toEqual({ from: '2026-11-18', to: '2026-11-25' })
    expect(ranked.rises.map((m) => m.row.row_id)).toEqual(['c', 'a'])
    expect(ranked.falls.map((m) => m.row.row_id)).toEqual(['b'])
    expect(ranked.leftOut).toBe(2)
    // A tie in size goes to the latest window.
    expect(rankMovers([over('old', 3, '2026-11-01', '2026-11-08'), over('new', 1, '2026-11-24', '2026-12-01')]).window).toEqual({
      from: '2026-11-24',
      to: '2026-12-01',
    })
  })

  it('never ranks a stale row (a product no longer quoted)', () => {
    expect(rankMovers([row('stale-a', 40), row('b', 2)]).rises.map((m) => m.row.row_id)).toEqual(['b'])
  })

  it('leaves out rows whose change is not comparable or has no percentage', () => {
    const { rises, falls } = rankMovers([row('x', 50, false), row('y', null), row('z', 4)])
    expect(rises.map((m) => m.row.row_id)).toEqual(['z'])
    expect(falls).toEqual([])
  })
})

describe('changeText', () => {
  it('prints a change that rounds to zero as 0,00 %, never with a minus sign', () => {
    const c = (pct: number) => ({ interval: 'previous', basis: 'week', to_period: '2026-11-25', from_period: null, comparable: true, pct_change: pct, entities: 1 }) as Parameters<typeof changeText>[0]
    expect(changeText(c(-0.001))).not.toContain('−')
    expect(changeText(c(-0.001))).not.toContain('-')
    expect(changeText(c(-0.5))).toMatch(/0,50/)
  })
})

describe('TopMovers layout', () => {
  it('gives a name its own line in a narrow column instead of cutting it to «B…»', async () => {
    const { readFileSync } = await import('node:fs')
    const css = readFileSync(new URL('./TopMovers.module.css', import.meta.url), 'utf8')
    expect(css).toMatch(/\.side \{[^}]*container-type: inline-size;/)
    expect(css).toMatch(/@container \(max-width: 22rem\) \{\s*\.name \{\s*grid-column: 1 \/ -1;\s*white-space: normal;/)
    // …and the price wraps instead of running under the change badge.
    expect(css).toMatch(/\.price \{\s*min-width: 0;\s*white-space: normal;\s*\}\s*\}/)
  })
})
