import { describe, expect, it } from 'vitest'
import { DOCUMENTS, ENTRIES, RATES, dataset, entry, seriesResult } from './fixtures.test-helpers'
import {
  currentVersion,
  effectivePeriod,
  entryHref,
  entryName,
  geographyLabel,
  latestEdition,
  marketSide,
  matchesSearch,
  parseGoodsParams,
  primaryPriceType,
  rateOn,
  seriesChart,
  todayIso,
  toGoodsParams,
  visibleCoverage,
  visibleEntries, coverageTags, sourceName } from './model'

const plain = (s: string) => s.replace(/ | /g, ' ')

describe('goods URL state', () => {
  it('round-trips and drops invalid or default values', () => {
    const p = parseGoodsParams(new URLSearchParams('registry=essential_goods&as_of=2025-01-01&q=shakar&covered=1&eval=1'))
    expect(p).toEqual({ registry: 'essential_goods', asOf: '2025-01-01', q: 'shakar', covered: true, synthetic: true })
    expect(toGoodsParams(p).toString()).toBe('registry=essential_goods&as_of=2025-01-01&q=shakar&covered=1&eval=1')
    expect(parseGoodsParams(new URLSearchParams('registry=other&as_of=01.01.2025'))).toEqual({
      registry: null,
      asOf: null,
      q: '',
      covered: false,
      synthetic: false,
    })
    expect(toGoodsParams(parseGoodsParams(new URLSearchParams(''))).toString()).toBe('')
  })

  it('links an entry page with the date and mode it was read in', () => {
    expect(entryHref({ id: 'el/2' }, { asOf: '2025-01-01', synthetic: true })).toBe('/tovarlar/el%2F2?as_of=2025-01-01&eval=1')
    expect(entryHref({ id: 'el-2' }, { asOf: null, synthetic: false })).toBe('/tovarlar/el-2')
  })
})

describe('registry entries', () => {
  it('names an entry in Uzbek Latin when the text has it, else as written in the act', () => {
    expect(entryName(entry())).toBe('Shakar')
    expect(entryName(entry({ name_uz: null }))).toBe('Шакар')
    expect(entryName(entry({ name_uz: '  ' }))).toBe('Шакар')
  })

  it('searches every name, the position and the code, folding apostrophe forms', () => {
    const galla = ENTRIES[1]
    expect(matchesSearch(galla, "g'alla")).toBe(true)
    expect(matchesSearch(galla, 'G‘ALLA')).toBe(true)
    expect(matchesSearch(entry(), 'сахар')).toBe(true)
    expect(matchesSearch(entry(), '1701')).toBe(true)
    expect(matchesSearch(entry(), 'sement')).toBe(false)
  })

  it('orders by position numerically and filters by coverage in the active mode', () => {
    expect(visibleEntries(ENTRIES, { q: '', covered: false, synthetic: false }).map((e) => e.position)).toEqual(['1', '2', '10'])
    expect(visibleEntries(ENTRIES, { q: '', covered: true, synthetic: false }).map((e) => e.id)).toEqual(['el-2'])
    expect(visibleEntries(ENTRIES, { q: '', covered: true, synthetic: true }).map((e) => e.id)).toEqual(['el-2'])
  })

  it('never shows observed and synthetic coverage together', () => {
    expect(visibleCoverage(entry(), false).map((c) => c.data_class)).toEqual(['observed_public'])
    expect(visibleCoverage(entry(), true).map((c) => c.data_class)).toEqual(['synthetic_evaluation'])
    const estimated = entry({ coverage: [{ dataset_id: 'x', data_class: 'estimated_parameters', label: 'x' }] })
    expect(visibleCoverage(estimated, false)).toEqual([])
    expect(visibleCoverage(estimated, true)).toEqual([])
  })

  it('formats effective periods and finds the latest edition', () => {
    expect(plain(effectivePeriod({ effective_from: '2017-11-14', effective_to: null }))).toBe('14.11.2017 dan')
    expect(plain(effectivePeriod({ effective_from: null, effective_to: '2025-01-01' }))).toBe('01.01.2025 gacha')
    expect(plain(effectivePeriod({ effective_from: '2017-11-14', effective_to: '2025-01-01' }))).toBe('14.11.2017 – 01.01.2025')
    expect(latestEdition([entry({ edition_date: '2024-09-11' }), entry(), entry({ edition_date: null })])).toBe('2024-12-28')
    expect(latestEdition([])).toBeNull()
  })

  it('reads today as a calendar date', () => {
    expect(todayIso(new Date(2026, 0, 5, 23, 59))).toBe('2026-01-05')
  })
})

describe('legal sources', () => {
  it('picks the version in force, else the newest retrieved', () => {
    expect(currentVersion(DOCUMENTS[0])?.id).toBe('v2')
    const noCurrent = { versions: DOCUMENTS[0].versions.map((v) => ({ ...v, status: 'superseded' as const })) }
    expect(currentVersion(noCurrent)?.id).toBe('v2')
    expect(currentVersion(DOCUMENTS[1])).toBeUndefined()
  })

  it('finds the reference rate in force on a date from its published periods', () => {
    expect(rateOn(RATES, '2026-12-02')?.value).toBe('13.5')
    expect(rateOn(RATES, '2025-03-13')?.value).toBe('14')
    expect(rateOn(RATES, '2024-01-01')).toBeUndefined()
  })
})

describe('observed product series', () => {
  it('puts exchange and wholesale on one side and retail on the other', () => {
    expect(marketSide(dataset())).toBe('wholesale')
    expect(marketSide(dataset({ market_type: 'wholesale' }))).toBe('wholesale')
    expect(marketSide(dataset({ market_type: 'retail' }))).toBe('retail')
    expect(primaryPriceType(dataset())).toBe('range_min')
    expect(primaryPriceType(dataset({ price_types: [{ price_type: 'avg', label_uz: 'O‘rtacha', primary: false }] }))).toBe('avg')
  })

  it('names a dataset\u2019s geographic level, and says so when the server knows none', () => {
    expect(geographyLabel('district')).toBe('Tumanlar')
    expect(geographyLabel('region')).toBe('Viloyatlar')
    expect(geographyLabel(null)).toBe('Hudud darajasi ko‘rsatilmagan')
  })

  it('charts the price measures over the date dimension and leaves counts in the table', () => {
    const chart = seriesChart(seriesResult(), 'k')!
    expect(chart.descriptor.x_axis).toMatchObject({ column: 'period', scale: 'time' })
    expect(chart.descriptor.series.map((s) => s.y_column)).toEqual(['value'])
    expect(chart.descriptor.y_axes[0]).toMatchObject({ column: 'value', label: 'Narx', zero_based: false })
    expect(seriesChart(seriesResult({ tables: [] }), 'k')).toBeNull()
    const empty = seriesResult()
    empty.tables![0] = { ...empty.tables![0], rows: [], row_count: 0 }
    expect(seriesChart(empty, 'k')).toBeNull()
    // A window with only gap rows (null prices, observations = 0) has nothing to draw.
    const gaps = seriesResult()
    gaps.tables![0] = { ...gaps.tables![0], rows: [['2024-01-02', null, 0], ['2024-01-03', null, 0]], row_count: 2 }
    expect(seriesChart(gaps, 'k')).toBeNull()
  })

  it('draws both bounds of a range series as separate lines', () => {
    const range = seriesResult()
    range.tables![0] = {
      ...range.tables![0],
      columns: [
        { name: 'period', type: 'date', role: 'dimension', label_uz: 'Sana' },
        { name: 'value_min', type: 'decimal', role: 'measure', label_uz: 'Minimal' },
        { name: 'value_max', type: 'decimal', role: 'measure', label_uz: 'Maksimal' },
        { name: 'observations', type: 'integer', role: 'measure', label_uz: 'Kuzatuvlar' },
        { name: 'entities', type: 'integer', role: 'measure', label_uz: 'Sotuvchilar' },
      ],
      rows: [['2024-01-02', '1', '2', 3, 2], ['2024-01-03', null, null, 0, 0]],
    }
    // Another table first: the chart still reads the contract's `series` table.
    range.tables = [{ name: 'notes', title_uz: 'Izoh', columns: [], rows: [], row_count: 0 }, range.tables![0]]
    const chart = seriesChart(range, 'k')!
    expect(chart.table.name).toBe('series')
    expect(chart.descriptor.series.map((s) => [s.y_column, s.role])).toEqual([
      ['value_min', 'primary'],
      ['value_max', 'group'],
    ])
  })
})

describe('coverage tags', () => {
  it('names a source by its domain, else by the part before a colon or dash', () => {
    expect(sourceName('narx.stat.uz: hudud va tuman o‘rtacha narxlari (haftalik)')).toBe('narx.stat.uz')
    expect(sourceName('uzex.uz haftalik kotirovkalari (mahsulot darajasi)')).toBe('uzex.uz')
    expect(sourceName('SIAT: Toshkent bozorlaridagi o‘rtacha narxlar (oylik)')).toBe('SIAT')
    expect(sourceName('Sintetik baholash — tashkilotchi namunasi')).toBe('Sintetik baholash')
    expect(sourceName('Tashkilotchi namunasi')).toBe('Tashkilotchi namunasi')
    // A domain is one source whatever its case.
    expect(sourceName('UZEX.uz kotirovkalari')).toBe('uzex.uz')
  })

  it('groups datasets by source within one class and never merges two classes', () => {
    const tags = coverageTags([
      { dataset_id: 'a', data_class: 'observed_public', label: 'uzex.uz narx darajalari' },
      { dataset_id: 'b', data_class: 'aggregated_observations', label: 'narx.stat.uz: hududlar' },
      { dataset_id: 'c', data_class: 'observed_public', label: 'uzex.uz haftalik kotirovkalari' },
      { dataset_id: 'd', data_class: 'synthetic_evaluation', label: 'uzex.uz namunasi' },
    ])
    expect(tags).toEqual([
      { source: 'uzex.uz', dataClass: 'observed_public', labels: ['uzex.uz narx darajalari', 'uzex.uz haftalik kotirovkalari'] },
      { source: 'narx.stat.uz', dataClass: 'aggregated_observations', labels: ['narx.stat.uz: hududlar'] },
      { source: 'uzex.uz', dataClass: 'synthetic_evaluation', labels: ['uzex.uz namunasi'] },
    ])
  })
})
