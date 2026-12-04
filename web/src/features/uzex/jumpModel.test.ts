import { describe, expect, it } from 'vitest'
import { episode, row } from './fixtures.test-helpers'
import { addDays, explanationHref, focusEpisodes, formatDayRange, jumpHref, jumpTitle, jumpWindow, latestObserved, panelSeries, sharedPriceRange } from './jumpModel'

describe('jump model', () => {
  it('writes the chosen days the Uzbek way', () => {
    expect(formatDayRange('2024-07-08', '2024-07-10')).toBe('8–10-iyul 2024')
    expect(formatDayRange('2024-06-29', '2024-07-03')).toBe('29-iyun – 3-iyul 2024')
    expect(formatDayRange('2024-12-30', '2025-01-02')).toBe('30-dekabr 2024 – 2-yanvar 2025')
    expect(formatDayRange('2024-07-08', '2024-07-08')).toBe('8-iyul 2024')
    expect(jumpTitle('Shakar TS-2 · 50 kg qop', '2024-07-08', '2024-07-10')).toBe('Birjada shakar TS-2 · 8–10-iyul 2024')
    expect(jumpTitle('AI-92 benzin', '2024-07-08', '2024-07-10')).toBe('Birjada AI-92 benzin · 8–10-iyul 2024')
  })

  it('pads the chosen days by a week on each side, across months and years', () => {
    expect(addDays('2024-03-01', -1)).toBe('2024-02-29')
    expect(jumpWindow('2024-12-30', '2025-01-02')).toEqual({ from: '2024-12-23', to: '2025-01-09' })
  })

  it('links an episode to its days for every seller of its product and price type', () => {
    const href = jumpHref(episode(), false)
    const url = new URL(href, 'http://x')
    expect(url.pathname).toBe('/uzex/davr')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      dataset: 'uzex_sugar',
      product: 'sugar',
      price_type: 'range_min',
      from: '2024-01-03',
      to: '2024-01-05',
    })
    expect(new URL(jumpHref(episode(), true), 'http://x').searchParams.get('eval')).toBe('1')
  })

  it('builds a seller line with gaps for missing days, no non-trading days, and its own first rise', () => {
    const dates = ['2024-01-02', '2024-01-03', '2024-01-04', '2024-01-05', '2024-01-06', '2024-01-08']
    const other = episode({ series_key: 'ds|E2|sugar|range_min', episode_key: 'E2:x' })
    const s = panelSeries(row(), dates, [other, episode()])
    expect(s.points).toEqual([
      ['2024-01-02', 1000],
      ['2024-01-03', 1010],
      ['2024-01-04', null],
      ['2024-01-05', 1080],
      ['2024-01-08', 1080],
    ])
    // Matched by series key: another seller's episode never lands on this panel.
    expect(s.episodes.map((e) => e.episode.episode_key)).toEqual(['E1:2024-01-03'])
    expect(s.episodes[0]).toMatchObject({ firstPrice: 1010, firstChangePct: 1 })
  })

  it('keeps the episodes that touch the chosen days', () => {
    const s = panelSeries(row(), [], [episode()])
    expect(focusEpisodes(s.episodes, { from: '2024-01-05', to: '2024-01-09' })).toHaveLength(1)
    expect(focusEpisodes(s.episodes, { from: '2024-01-06', to: '2024-01-09' })).toHaveLength(0)
  })

  it('puts every panel on one price scale and finds the latest observed day', () => {
    const a = row()
    const b = row({ cells: [{ date: '2024-01-09', status: 'observed', price: '1200' }, { date: '2024-01-10', status: 'missing' }] })
    const range = sharedPriceRange([a, b])!
    expect(range.min).toBeLessThan(1000)
    expect(range.max).toBeGreaterThan(1200)
    expect(sharedPriceRange([row({ cells: [] })])).toBeNull()
    expect(latestObserved([a, b])).toBe('2024-01-09')
  })
})

describe('explanationHref (GAPS 04.5)', () => {
  it('prefills dna’s request page with the episode’s dataset, product, enterprise, price type and window', () => {
    const href = explanationHref({
      dataset_id: 'uzex_monitoring',
      product_key: 'sugar~t',
      entity_id: 'E-1',
      price_type: 'range_min',
      start_date: '2026-10-01',
      end_date: '2026-10-09',
      data_class: 'observed_public',
    })
    const url = new URL(href, 'http://x')
    expect(url.pathname).toBe('/narx-izohi')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      dataset: 'uzex_monitoring',
      product: 'sugar~t',
      entity: 'E-1',
      price_type: 'range_min',
      start: '2026-10-01',
      end: '2026-10-09',
    })
  })

  it('keeps the synthetic mode for the organizer’s sample and leaves out what the item lacks', () => {
    const url = new URL(
      explanationHref({
        dataset_id: 'uzex_registry_sample',
        product_key: 'urea',
        entity_id: null,
        price_type: null,
        start_date: '2026-10-01',
        end_date: '2026-10-02',
        data_class: 'synthetic_evaluation',
      }),
      'http://x',
    )
    expect(url.searchParams.get('eval')).toBe('1')
    expect(url.searchParams.has('entity')).toBe(false)
    expect(url.searchParams.has('price_type')).toBe(false)
  })
})
