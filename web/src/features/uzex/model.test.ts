import { describe, expect, it } from 'vitest'
import {
  DEFAULT_FILTERS,
  activeFilterCount,
  eligibleDatasets,
  parseFilters,
  seriesSearch,
  toMatrixQuery,
  toQueryString,
  toSearchParams,
  withFilters,
} from './filters'
import { DATASETS, DATES, LEGEND, enterpriseSeries, episode, row, signal } from './fixtures.test-helpers'
import {
  alignCells,
  cellDirection,
  cellTone,
  describeCell,
  episodeSpans,
  fitDayWidth,
  formatPrice,
  legendMap,
  sparkSegments,
} from './matrixModel'
import { flagLabels, formatLines, formatValue } from './present'
import {
  boundOrder,
  evidencePoints,
  focusDay,
  moveOn,
  pairedPriceType,
  pickEpisode,
  rulesForEpisode,
  signalsForEpisode,
  zoomWindow,
} from './seriesModel'
import type { MatrixCell } from './types'

/** Uzbek number formatting groups digits with a narrow no-break space; compare with plain spaces. */
const plain = (s: string) => s.replace(/\u202f/g, ' ')

describe('filters in the URL', () => {
  it('round-trips every filter and leaves defaults out', () => {
    const f = {
      ...DEFAULT_FILTERS,
      dataset: 'uzex_sugar',
      registry: 'essential_goods' as const,
      products: ['sugar', 'flour'],
      entities: ['E1'],
      priceType: 'range_max',
      from: '2024-01-02',
      to: '2024-03-31',
      mode: 'non_decreasing' as const,
      minMove: 0.5,
      sort: 'cumulative_desc' as const,
      page: 2,
      synthetic: true,
      view: 'change' as const,
    }
    const params = toSearchParams(f)
    expect(parseFilters(params)).toEqual(f)
    expect(toSearchParams(DEFAULT_FILTERS).toString()).toBe('')
  })

  it('falls back to defaults on hand-edited values', () => {
    const f = parseFilters(
      new URLSearchParams('mode=fast&sort=x&min_move=99&page=-3&from=2024-02-30&to=nope&registry=other&view=big'),
    )
    expect(f.mode).toBe('strict')
    expect(f.sort).toBe('consecutive_desc')
    expect(f.minMove).toBe(0)
    expect(f.page).toBe(0)
    expect(f.from).toBeNull()
    expect(f.to).toBeNull()
    expect(f.registry).toBeNull()
    expect(f.view).toBe('both')
  })

  it('deduplicates list filters', () => {
    expect(parseFilters(new URLSearchParams('product=a&product=a&product=b')).products).toEqual(['a', 'b'])
  })

  it('builds the matrix request and needs a dataset', () => {
    expect(toMatrixQuery(DEFAULT_FILTERS)).toBeNull()
    const q = toMatrixQuery({ ...DEFAULT_FILTERS, dataset: 'd', products: ['sugar'], page: 3, minMove: 1 })
    expect(q).toMatchObject({ dataset_id: 'd', product_key: ['sugar'], offset: 300, limit: 100, min_move_pct: 1 })
    expect(toQueryString(q!)).toBe(
      'dataset_id=d&product_key=sugar&mode=strict&min_move_pct=1&sort=consecutive_desc&limit=100&offset=300',
    )
  })

  it('returns to the first page when a filter changes, not when paging or the cell view changes', () => {
    const f = { ...DEFAULT_FILTERS, page: 4 }
    expect(withFilters(f, { mode: 'non_decreasing' }).page).toBe(0)
    expect(withFilters(f, { page: 5 }).page).toBe(5)
    expect(withFilters(f, { view: 'price' }).page).toBe(4)
  })

  it('counts the filters an analyst set', () => {
    expect(activeFilterCount(DEFAULT_FILTERS)).toBe(0)
    expect(activeFilterCount({ ...DEFAULT_FILTERS, products: ['a', 'b'], minMove: 1 })).toBe(3)
  })

  it('lists synthetic datasets only in synthetic evaluation mode, and never mixes them with observed ones', () => {
    expect(eligibleDatasets(DATASETS, false).map((d) => d.dataset_id)).toEqual(['uzex_sugar'])
    expect(eligibleDatasets(DATASETS, true).map((d) => d.dataset_id)).toEqual(['uzex_registry_sample'])
  })

  it('links a row to its series page with the episode or date', () => {
    const r = row({ current_episode: { episode_key: 'K', start_date: '2024-01-03', end_date: '2024-01-05', before_price: '1', end_price: '2', cumulative_pct: 1, increases: 1, status: 'ongoing' } })
    expect(seriesSearch(r, 'ds', false, null)).toBe('dataset=ds&product=sugar&price_type=range_min&episode=K')
    expect(seriesSearch(r, 'ds', true, '2024-01-05')).toBe('dataset=ds&product=sugar&price_type=range_min&date=2024-01-05&eval=1')
  })
})

describe('matrix model', () => {
  const legend = legendMap(LEGEND)

  it('aligns cells to the date axis and leaves absent dates empty', () => {
    const r = row({ cells: row().cells.filter((c) => c.date !== '2024-01-04') })
    const aligned = alignCells(r, DATES)
    expect(aligned).toHaveLength(DATES.length)
    expect(aligned[2]).toBeUndefined()
    expect(aligned[3]?.price).toBe('1080')
  })

  it('groups an episode across an unobserved day but not across an observed non-member', () => {
    const cells = alignCells(row(), DATES)
    expect(episodeSpans(cells)).toEqual([null, 'start', 'mid', 'end', null, null])

    const c = (date: string, flags: MatrixCell['flags'], status: MatrixCell['status'] = 'observed'): MatrixCell => ({ date, status, flags })
    const broken = [c('a', ['episode_start']), c('b', ['unchanged']), c('c', ['episode'])]
    expect(episodeSpans(broken)).toEqual(['single', null, 'single'])
  })

  it('starts a new band at a new episode_start even when adjacent', () => {
    const c = (flags: MatrixCell['flags']): MatrixCell => ({ date: 'x', status: 'observed', flags })
    expect(episodeSpans([c(['episode_start']), c(['episode']), c(['episode_start']), c(['episode'])])).toEqual([
      'start',
      'end',
      'start',
      'end',
    ])
  })

  it('takes red only from legend items the API marks as conditions', () => {
    const cells = alignCells(row(), DATES)
    expect(cellTone(cells[3], legend)).toBe('critical')
    expect(cellTone(cells[1], legend)).toBeNull()
    // The same flag without tone "flag" in the legend is not red.
    const neutral = legendMap(LEGEND.map((l) => ({ ...l, tone: 'neutral' as const })))
    expect(cellTone(cells[3], neutral)).toBeNull()
  })

  it('reads the movement from flags, with below_min_move winning', () => {
    const cells = alignCells(row(), DATES)
    expect(cellDirection(cells[1])).toBe('up')
    expect(cellDirection(cells[5])).toBe('flat')
    expect(cellDirection(cells[2])).toBeNull()
    expect(cellDirection({ date: 'x', status: 'observed', flags: ['increase', 'below_min_move'] })).toBe('small')
  })

  it('names a cell with its status, values and the legend meaning of each flag', () => {
    const r = row()
    const cells = alignCells(r, DATES)
    expect(plain(describeCell(r, DATES[3], cells[3], legend))).toBe(
      'Korxona E1, 05.01.2024, Kuzatilgan, 1 080 so‘m/t, o‘zgarish +6,93%, Keskin o‘sish, Epizod ichida, Narx oshdi',
    )
    expect(describeCell(r, DATES[2], cells[2], legend)).toBe('Korxona E1, 04.01.2024, Savdo kuni, kuzatuv yo‘q')
  })

  it('formats exact decimal prices without float rounding', () => {
    expect(plain(formatPrice('8450000'))).toBe('8 450 000')
    expect(plain(formatPrice('1234.50', 'so‘m'))).toBe('1 234,50 so‘m')
    expect(formatPrice(null)).toBe('–')
  })

  it('breaks the sparkline at a missing trading day, skips non-trading days and never interpolates', () => {
    const cells = alignCells(row(), DATES)
    const segments = sparkSegments(cells, 50, 20)
    // 1000, 1010 | missing trading day | 1080, (non-trading day skipped) 1080
    expect(segments).toHaveLength(2)
    expect(segments[0].d.startsWith('M0.0,')).toBe(true)
    expect(segments[1].d.split('L')).toHaveLength(2)
    // An isolated observation between two missing days is drawn as a dot.
    const c = (date: string, status: MatrixCell['status'], price?: string): MatrixCell => ({ date, status, price })
    const dot = sparkSegments([c('a', 'observed', '1'), c('b', 'missing'), c('c', 'observed', '2'), c('d', 'missing'), c('e', 'observed', '3')], 40, 20)
    expect(dot.map((s) => s.d.endsWith('l0,0'))).toEqual([true, true, true])
    expect(sparkSegments([cells[0]], 50, 20)).toEqual([])
  })
})

describe('series page model', () => {
  const eps = [
    episode({ episode_key: 'old', before_date: '2024-01-02', start_date: '2024-01-03', end_date: '2024-01-05', status: 'closed' }),
    episode({ episode_key: 'new', before_date: '2024-02-01', start_date: '2024-02-02', end_date: '2024-02-06', status: 'ongoing' }),
  ]

  it('opens on the named episode, else the one containing the date, else the latest ongoing', () => {
    expect(pickEpisode(eps, 'old', null)?.episode_key).toBe('old')
    expect(pickEpisode(eps, 'missing', '2024-01-04')?.episode_key).toBe('old')
    expect(pickEpisode(eps, null, '2024-02-01')?.episode_key).toBe('new')
    expect(pickEpisode(eps, null, null)?.episode_key).toBe('new')
    expect(pickEpisode([], null, null)).toBeUndefined()
  })

  it('takes evidence rows from the day before the episode to its end', () => {
    const s = enterpriseSeries()
    expect(evidencePoints(s.points, s.episodes[0]).map((p) => p.date)).toEqual(['2024-01-02', '2024-01-03', '2024-01-04', '2024-01-05'])
  })

  it('matches overlapping signals and the recorded rule version', () => {
    const ep = episode()
    expect(signalsForEpisode([signal(), signal({ signal_key: 'later', start_date: '2024-03-01', end_date: '2024-03-02' })], ep)).toHaveLength(1)
    const rules = [
      { rule_id: 'a', version: 'v1', params: {}, description_uz: '', legal_basis: null, active: true },
      { rule_id: 'b', version: 'v2', params: {}, description_uz: '', legal_basis: null, active: true },
    ]
    expect(rulesForEpisode(rules, ep).map((r) => r.rule_id)).toEqual(['a'])
  })
})

describe('upload lineage', () => {
  it('compresses line ids into ranges', () => {
    expect(formatLines(['line:3', 'line:1', 'line:2', 'line:7', 'line:9', 'line:10'])).toBe('1–3, 7, 9–10')
    expect(formatLines(['obs-1'])).toBe('obs-1')
  })
})

describe('chart drill-down window', () => {
  const dates = Array.from({ length: 40 }, (_, i) => `d${String(i).padStart(2, '0')}`)

  it('shows the whole series without an episode', () => {
    expect(zoomWindow(dates, undefined)).toEqual({ startValue: 'd00', endValue: 'd39' })
    expect(zoomWindow([], undefined)).toBeUndefined()
  })

  it('frames the episode with context on both sides, clamped to the series', () => {
    // Episode d10..d14 (4 steps): context max(5, 2) = 5 trading days each side.
    expect(zoomWindow(dates, { before_date: 'd10', end_date: 'd14' })).toEqual({ startValue: 'd05', endValue: 'd19' })
    // A long episode d02..d30: context ceil(28/2) = 14, clamped at both ends.
    expect(zoomWindow(dates, { before_date: 'd02', end_date: 'd30' })).toEqual({ startValue: 'd00', endValue: 'd39' })
    // Ends that are not listed (e.g. a day outside the trading calendar) snap inward to the listed days.
    expect(zoomWindow(dates, { before_date: 'd09x', end_date: 'd14x' })).toEqual({ startValue: 'd05', endValue: 'd19' })
    // An episode outside the series: the whole series.
    expect(zoomWindow(dates, { before_date: 'e00', end_date: 'e05' })).toEqual({ startValue: 'd00', endValue: 'd39' })
  })
})

describe('signal values', () => {
  it('shows API decimal strings as numbers and leaves codes and dates readable', () => {
    const plain = (v: string) => v.replace(/[\u00a0\u202f]/g, ' ')
    expect(plain(formatValue('12860000.0000'))).toBe('12 860 000')
    expect(plain(formatValue('3.1100'))).toBe('3,110')
    expect(formatValue('2024-07-05')).toBe('05.07.2024')
    expect(formatValue('weekday_rule')).toBe('weekday_rule')
    expect(formatValue(null)).toBe('–')
  })

  it('names the day flags of the evidence table as the API legend does', () => {
    expect(flagLabels(['increase', 'episode_start', 'episode', 'consecutive_increase'])).toBe(
      'Narx oshdi, O‘sish epizodi boshlandi, O‘sish epizodi ichida, Ketma-ket o‘sishlar',
    )
    expect(flagLabels([])).toBe('–')
    expect(flagLabels(undefined)).toBe('–')
  })
})

describe('day column width', () => {
  it('fills the visible date area exactly with the latest days, so no column opens half hidden', () => {
    // 1440 px: 606 px for dates between the sticky seller and metrics columns; six 92 px days fit, 54 px remain
    expect(fitDayWidth(Array(21).fill(true), 92, 20, 606)).toBe(101)
    // a non-trading day keeps its 20 px; the two trading days among the last three share what remains
    expect(fitDayWidth([true, true, true, false, true, true], 92, 20, 250)).toBe(115)
    // everything fits: the base width stays, and there is no scroll
    expect(fitDayWidth([true, false, true], 92, 20, 400)).toBe(92)
    expect(fitDayWidth([true, true], 92, 20, 0)).toBe(92)
  })
})

describe('the signal page’s day and bounds (directive 12 §3)', () => {
  const at = (date: string, price: string | null, change_pct: number | null = null): MatrixCell => ({
    date,
    status: price === null ? 'non_trading' : 'observed',
    price,
    change_pct,
    change_abs: null,
    flags: [],
    observation_ids: [],
  })
  const points = [at('2026-11-13', '11515999'), at('2026-11-14', null), at('2026-11-16', '11525000', 0.078161), at('2026-11-17', '15550999', 34.932746)]

  it('pairs the minimum with the maximum only where the dataset offers both', () => {
    expect(pairedPriceType('range_max', ['range_min', 'range_max'])).toBe('range_min')
    expect(pairedPriceType('range_min', ['range_min', 'range_max'])).toBe('range_max')
    expect(pairedPriceType('range_min', ['range_min'])).toBeNull()
    expect(pairedPriceType('executed', ['executed', 'range_min', 'range_max'])).toBeNull()
    expect(pairedPriceType(null, ['range_min'])).toBeNull()
    expect(['range_min', 'executed', 'range_max'].sort(boundOrder)).toEqual(['range_max', 'range_min', 'executed'])
  })

  it('reads the link’s day when it is a valid date, else the episode’s last day, else the last observation', () => {
    const ep = episode({ end_date: '2026-11-16' })
    expect(focusDay('2026-11-17', ep, points)).toBe('2026-11-17')
    expect(focusDay('17.11.2026', ep, points)).toBe('2026-11-16')
    expect(focusDay(null, undefined, points)).toBe('2026-11-17')
    expect(focusDay(null, undefined, [])).toBeUndefined()
  })

  it('compares a day with the observation before it, across days without one', () => {
    expect(moveOn(points, '2026-11-17')).toMatchObject({ point: { price: '15550999', change_pct: 34.932746 }, previous: { date: '2026-11-16' } })
    expect(moveOn(points, '2026-11-16').previous?.date).toBe('2026-11-13')
    expect(moveOn(points, '2026-11-13')).toEqual({ point: points[0], previous: undefined })
    // A day without an observation has no move; the last observation before it is still named.
    expect(moveOn(points, '2026-11-15')).toEqual({ previous: points[0] })
  })
})
