import { describe, expect, it } from 'vitest'
import type { MarketWatchRow } from '../ticker/types'
import {
  DEFAULT_FILTERS,
  direction,
  firstChange,
  formatChange,
  hasBenchmark,
  heatStep,
  matchesSearch,
  shownGroups,
  terminalHeatmapQuery,
  watchQuery,
} from './model'
import type { MarketWatchGroup } from '../ticker/types'

const row = (over: Partial<MarketWatchRow> = {}) =>
  ({
    product_label: 'Shakar',
    spec_label: 'Oq shakar, qadoqsiz',
    source_label: 'Сахар-песок',
    category: 'Oziq-ovqat',
    changes: [],
    benchmark: null,
    ...over,
  }) as unknown as MarketWatchRow

describe('market-watch panel model', () => {
  it('sends registry, market and region to the server and keeps the search local', () => {
    expect(watchQuery(DEFAULT_FILTERS)).toEqual({ registry: 'essential_goods' })
    expect(watchQuery({ search: 'shakar', registry: 'all', market: 'retail', region: '1726' })).toEqual({
      market: 'retail',
      region: '1726',
    })
  })

  it('never shows the synthetic demo group, and keeps the observed and organizer-sample groups', () => {
    const group = (name: string, demo: boolean) => ({ group: name, demo, rows: [] }) as unknown as MarketWatchGroup
    const groups = [group('observed', false), group('synthetic', false), group('demo', true)]
    expect(shownGroups(groups).map((g) => g.group)).toEqual(['observed', 'synthetic'])
  })

  it('asks for observed prices on the terminal heatmap, with the terminal market and region', () => {
    const watch = watchQuery({ ...DEFAULT_FILTERS, market: 'retail', region: '1726' })
    expect(terminalHeatmapQuery({ market: 'retail', region: '1726', origin: null })).toEqual(watch)
    expect(terminalHeatmapQuery({ market: 'retail', region: '1726', origin: 'observed' })).toEqual({
      ...watch,
      origin: 'observed',
    })
    expect(terminalHeatmapQuery({ market: null, region: null, origin: 'synthetic' })).toEqual({
      registry: 'essential_goods',
      origin: 'observed',
    })
  })

  it('searches the product, specification and source text, ignoring case and apostrophe forms', () => {
    expect(matchesSearch(row(), 'SHAK')).toBe(true)
    expect(matchesSearch(row(), 'сахар')).toBe(true)
    expect(matchesSearch(row({ product_label: 'Bug‘doy uni' }), "bug'doy")).toBe(true)
    expect(matchesSearch(row(), 'guruch')).toBe(false)
    expect(matchesSearch(row(), '  ')).toBe(true)
  })

  it('shows the first comparable change the server computed, never one it marked not comparable', () => {
    const changes = [
      { interval: 'previous', comparable: false, pct_change: null },
      { interval: '1W', comparable: true, pct_change: 2.5 },
    ] as MarketWatchRow['changes']
    expect(firstChange(row({ changes }))).toEqual({ pct: 2.5, label: '1 haftada' })
    expect(firstChange(row({ changes: [changes[0]] }))).toBeNull()
  })

  it('shows the benchmark column only when a provider filled it', () => {
    expect(hasBenchmark([row()])).toBe(false)
    const benchmark = { benchmark_id: 'intl.benchmark_deviation:KZ:kz-astana', label: 'Astana', deviation_pct: 33.88 }
    expect(hasBenchmark([row(), row({ benchmark } as Partial<MarketWatchRow>)])).toBe(true)
  })

  it('gives a computed change its market direction', () => {
    expect([direction(2.5), direction(-0.1), direction(0)]).toEqual(['up', 'down', 'flat'])
  })

  it('treats a change that rounds to 0,0 % as flat: neutral, with no sign', () => {
    expect([direction(-0.04), direction(0.049), direction(-0.05), direction(0.06)]).toEqual(['flat', 'flat', 'down', 'up'])
    expect(heatStep(-0.04, 5)).toBe(0)
    expect(formatChange(-0.04)).toBe(formatChange(0))
    expect(formatChange(-0.04)).not.toMatch(/[-−+]/)
    expect(formatChange(-1.25)).toMatch(/^[-−]/)
  })
})
