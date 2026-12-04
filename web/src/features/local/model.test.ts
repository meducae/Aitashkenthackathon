import { describe, expect, it } from 'vitest'
import { decimalSign, decimalsEqual, isDecimal, normalizeDecimal, numberToDecimal, subtractDecimal } from './decimal'
import { observationsResult, SOURCE_ROWS } from './fixtures.test-helpers'
import { DIRECTION_MARK, ROUNDING_RULE, changeSpoken, exactText, sourceText, formatChange, formatDayMonthUz, formatDayUz, formatPrice, formatWeekUz, linkText } from './format'
import {
  LEVEL_CLASSES,
  benchmarkOf,
  displayChange,
  displayValue,
  levelClasses,
  observationsAt,
  parseObservations,
  periodsOf,
  productIdOf,
  publishedBasis,
  seriesOf,
  unmatchedRows,
  weeksBetween,
  type DistrictObservation,
  labelledIndices,
  latestDay,
  parseRegionRows,
  type RegionObservation,
} from './model'
import type { AnalyticResult } from '../../api/generated/contracts'

describe('decimal', () => {
  it('subtracts the published texts exactly', () => {
    expect(subtractDecimal('12916.666666666666', '13000')).toBe('-83.333333333334')
    expect(subtractDecimal('12400', '12400')).toBe('0')
    expect(subtractDecimal('0.1', '0.3')).toBe('-0.2')
  })

  it('accepts plain notation only', () => {
    expect(isDecimal('12916.666666666666')).toBe(true)
    expect(isDecimal('-83')).toBe(true)
    for (const bad of ['1e3', '12 400', '12,4', '', 'NaN']) expect(isDecimal(bad)).toBe(false)
    expect(subtractDecimal('1e3', '1')).toBeNull()
  })

  it('compares, signs and normalises', () => {
    expect(decimalsEqual('13000', '13000.000')).toBe(true)
    expect(decimalSign('-0.000')).toBe(0)
    expect(decimalSign('-0.001')).toBe(-1)
    expect(normalizeDecimal('+13000.500')).toBe('13000.5')
    expect(numberToDecimal(12917)).toBe('12917')
    expect(numberToDecimal(1e-7)).toBe('0.0000001')
  })
})

describe('format', () => {
  it('prints dates in Uzbek', () => {
    expect(formatDayUz('2026-11-25')).toBe('25-noyabr 2026')
    expect(formatDayMonthUz('2026-11-09')).toBe('9-noyabr')
    expect(formatDayUz(null)).toBe('–')
  })

  it('rounds prices and changes to whole so‘m, half to even, with a typographic minus', () => {
    expect(formatPrice('12916.666666666666')).toBe('12\u202f917')
    expect(formatChange('-83.333333333334')).toBe('−83')
    expect(formatChange('250')).toBe('+250')
    expect(formatChange('0')).toBe('0')
    expect(formatChange('-0.5')).toBe('−0,50')
    expect(exactText('-83.333333333334')).toBe('−83,333333333334')
    expect(exactText('-83333.3333')).toBe('−83\u202f333,3333')
    expect(exactText('13000')).toBe('13\u202f000')
    expect(sourceText('-83.333333333334')).toBe('−83.333333333334')
    expect(ROUNDING_RULE).toContain('butun so‘mgacha')
  })

  it('shows a link value back verbatim, cut at 40 characters and never inside one, with control and direction characters made visible', () => {
    expect(linkText('2026-13-45')).toBe('2026-13-45')
    expect(linkText('x'.repeat(40))).toBe('x'.repeat(40))
    expect(linkText('x'.repeat(41))).toBe(`${'x'.repeat(40)}…`)
    // An emoji at the cut is kept whole or left out, never split into half a surrogate pair.
    const cut = linkText(`${'x'.repeat(39)}😀😀`)
    expect(cut).toBe(`${'x'.repeat(39)}😀…`)
    expect(/[\uD800-\uDFFF]/.test(cut.replace(/😀/g, ''))).toBe(false)
    expect(linkText('abc\u202Edef\u0000g')).toBe('abc\uFFFDdef\uFFFDg')
    expect(linkText('17262<b>')).toBe('17262<b>')
  })
})

describe('district observations', () => {
  const rows = parseObservations(observationsResult())
  const yashnobod = rows.find((r) => r.soato === '1726290' && r.period === '2026-11-23')!

  it('reads the endpoint rows by column name', () => {
    expect(rows).toHaveLength(SOURCE_ROWS.length)
    expect(yashnobod).toMatchObject({
      district: 'Yashnobod tumani',
      sourceDate: '2026-11-25',
      value: '12916666.6667',
      unit: 'so‘m/t',
      publishedValue: '12916.666666666666',
      publishedUnit: 'so‘m/kg',
      previousPeriod: '2026-11-16',
      previousSourceDate: '2026-11-18',
      previousPublishedValue: '13000',
      publishedChange: '-83.333333333334',
      change: '-83333.3333',
      sourceLine: 4515,
      observationId: '1726290:174:2026-11-23:district_average',
      previousObservationId: '1726290:174:2026-11-16:district_average',
    })
  })

  it('shows the published text and unit, and the service’s published change', () => {
    expect(displayValue(yashnobod)).toEqual({ value: '12916.666666666666', unit: 'so‘m/kg', published: true })
    const change = displayChange(yashnobod)!
    expect(change).toEqual({ value: '-83.333333333334', unit: 'so‘m/kg', basis: 'published', direction: 'down' })
    expect(`${DIRECTION_MARK[change.direction]} ${formatChange(change.value)}`).toBe('▼ −83')
    expect(changeSpoken(change)).toBe('pasayish, −83 so‘m/kg')
  })

  it('never puts the snapshot change beside a published value, and never computes a change itself', () => {
    const noPublished: DistrictObservation = { ...yashnobod, publishedChange: null }
    // On the published basis a row without the published change shows none (not −83333.3333 so‘m/t beside so‘m/kg).
    expect(displayChange(noPublished)).toBeNull()
    expect(displayChange(noPublished, false)).toMatchObject({ value: '-83333.3333', unit: 'so‘m/t', basis: 'snapshot' })
    expect(displayChange({ ...yashnobod, publishedChange: null, change: null })).toBeNull()
    // A published text without its unit label is never paired with the snapshot unit.
    expect(displayValue({ ...yashnobod, publishedUnit: null })).toEqual({ value: '12916666.6667', unit: 'so‘m/t', published: false })
    expect(displayChange({ ...yashnobod, publishedUnit: null })?.basis).toBe('snapshot')
  })

  it('uses one basis for a compared set: published only when every row has the same published unit', () => {
    const period = rows.filter((r) => r.period === '2026-11-23')
    expect(publishedBasis(period)).toBe(true)
    const mixed = [...period.slice(1), { ...period[0], publishedValue: null }]
    expect(publishedBasis(mixed)).toBe(false)
    expect(publishedBasis([...period.slice(1), { ...period[0], publishedUnit: 'so‘m/dona' }])).toBe(false)
    expect(publishedBasis([])).toBe(false)
    // On the snapshot basis every row, published or not, shows its snapshot value and change.
    expect(displayValue(yashnobod, false)).toEqual({ value: '12916666.6667', unit: 'so‘m/t', published: false })
    expect(displayChange(yashnobod, false)).toMatchObject({ value: '-83333.3333', unit: 'so‘m/t', basis: 'snapshot' })
  })

  it('marks no change as flat, and the first period as having none', () => {
    const chilonzor = rows.find((r) => r.soato === '1726294' && r.period === '2026-11-23')!
    expect(displayChange(chilonzor)?.direction).toBe('flat')
    const first = rows.find((r) => r.soato === '1726294' && r.period === '2026-11-09')!
    expect(displayChange(first)).toBeNull()
  })

  it('joins by SOATO code, and by the stat agency’s exact name when the snapshot has no code yet', () => {
    expect([...observationsAt(rows, '2026-11-23', '1726').keys()].sort()).toEqual(['1726273', '1726290', '1726294'])
    const named = parseObservations(observationsResult({ withoutSoato: true }))
    expect([...observationsAt(named, '2026-11-23', '1726').keys()].sort()).toEqual(['1726273', '1726290', '1726294'])
    expect(unmatchedRows(named, '1726')).toEqual([])
    // The same names mean nothing in another region.
    expect(observationsAt(named, '2026-11-23', '1703').size).toBe(0)
  })

  it('maps a row only into the region its code belongs to, never by its name elsewhere', () => {
    const andijon = { ...yashnobod, soato: '1703202' }
    expect(observationsAt([andijon], '2026-11-23', '1726').size).toBe(0)
    expect(unmatchedRows([andijon], '1726')).toHaveLength(1)
    expect([...observationsAt([andijon], '2026-11-23', '1703').keys()]).toEqual(['1703202'])
    expect(unmatchedRows([andijon], '1703')).toEqual([])
  })

  it('lists observed periods and one district’s series in order', () => {
    expect(periodsOf(rows)).toEqual(['2026-11-09', '2026-11-16', '2026-11-23'])
    expect(seriesOf(rows, '1726290', '1726').map((r) => r.publishedValue)).toEqual(['13000', '13000', '12916.666666666666'])
    expect(seriesOf(rows, '1726290', '1703')).toEqual([])
    expect(seriesOf(rows, null, '1726')).toEqual([])
  })

  it('names the newest period by its source day when its rows agree on one, and never by its first day', () => {
    expect(latestDay(rows.map((r) => ({ period: r.period, day: r.sourceDate })))).toBe('2026-11-25')
    expect(latestDay([{ period: '2026-11-23', day: '2026-11-25' }, { period: '2026-11-23', day: '2026-11-26' }])).toBeNull()
    expect(latestDay([{ period: '2026-11-23', day: null }])).toBeNull()
    expect(latestDay([])).toBeNull()
  })

  it('classes price levels between the observed minimum and maximum', () => {
    const { classes } = levelClasses(new Map([['a', 12250], ['b', 12400], ['c', 12916.67]]))
    expect(classes.get('a')).toBe(0)
    expect(classes.get('c')).toBe(LEVEL_CLASSES - 1)
    expect(levelClasses(new Map([['a', 5], ['b', 5]])).classes.get('a')).toBe(Math.floor(LEVEL_CLASSES / 2))
  })

  it('counts weeks and reads product ids', () => {
    expect(weeksBetween('2026-11-09', '2026-11-23')).toBe(2)
    expect(productIdOf('sugar~72c5b40d')).toBe('sugar')
    expect(productIdOf('sugar')).toBeNull()
  })
})

describe('labelledIndices', () => {
  it('labels every point while there are few', () => {
    expect(labelledIndices(3, 2)).toEqual([0, 1, 2])
    expect(labelledIndices(4, 0)).toEqual([0, 1, 2, 3])
  })

  it('always labels the selected point, then every k-th point outward from it', () => {
    expect(labelledIndices(9, 8)).toEqual([2, 5, 8])
    expect(labelledIndices(9, 4)).toEqual([1, 4, 7])
    expect(labelledIndices(5, 4)).toEqual([0, 2, 4])
  })

  it('anchors on the latest point when none is selected, and is empty without points', () => {
    expect(labelledIndices(9, -1)).toEqual([2, 5, 8])
    expect(labelledIndices(0, 0)).toEqual([])
  })
})

/** A regions endpoint answer: the stat agency's region rows of one week, as session data's service builds it. */
function regionsResult(rows: unknown[][], extra: { name: string; unit?: string | null }[] = []): AnalyticResult {
  const columns = [
    { name: 'region_id', type: 'string', role: 'identifier', label_uz: 'Hudud kodi' },
    { name: 'region', type: 'string', role: 'dimension', label_uz: 'Hudud' },
    { name: 'value', type: 'decimal', role: 'measure', label_uz: 'O‘rtacha narx', unit: 'so‘m/t', currency: 'UZS' },
    { name: 'previous_value', type: 'decimal', role: 'measure', label_uz: 'Oldingi davr', unit: 'so‘m/t' },
    { name: 'change', type: 'decimal', role: 'measure', label_uz: 'O‘zgarish', unit: 'so‘m/t' },
    { name: 'change_pct', type: 'decimal', role: 'measure', label_uz: 'O‘zgarish, %', unit: '%' },
    { name: 'observations', type: 'integer', role: 'measure', label_uz: 'Kuzatuvlar' },
    { name: 'entities', type: 'integer', role: 'measure', label_uz: 'Subyektlar' },
    ...extra.map((c) => ({ name: c.name, type: 'string', role: 'annotation', label_uz: c.name, unit: c.unit ?? null })),
  ]
  return {
    kind: 'observations.regions',
    params: { period: '2026-11-23', previous_period: '2026-11-16', level: 'region' },
    tables: [{ name: 'regions', title_uz: 'Shakar', columns, rows, row_count: rows.length }],
  } as unknown as AnalyticResult
}

describe('region rows', () => {
  // Toshkent shahri's sugar row of 25.11 (narxtahlil-2026-11-25.csv, line 4505) and of 18.11, in the snapshot unit.
  const TASHKENT = ['toshkent_shahri', 'Toshkent shahri', '12419264.0693', '12335930.7359', '83333.3334', '0.68', 1, 1]
  const PUBLISHED = [
    { name: 'published_value' },
    { name: 'published_unit' },
    { name: 'source_day' },
    { name: 'previous_source_day' },
    { name: 'published_change', unit: 'so‘m/kg' },
  ]

  it('reads the snapshot value per region code, leaves out a region without a value and counts unknown region ids', () => {
    const parsed = parseRegionRows(
      regionsResult([TASHKENT, ['andijon', 'Andijon', null, null, null, null, 0, 0], ['atlantis', 'Atlantis', '1', null, null, null, 1, 1]]),
    )
    expect(parsed.period).toBe('2026-11-23')
    expect(parsed.previousPeriod).toBe('2026-11-16')
    expect(parsed.unknownRegions).toBe(1)
    expect(parsed.rows).toHaveLength(1)
    expect(parsed.rows[0]).toMatchObject({ soato: '1726', regionId: 'toshkent_shahri', value: '12419264.0693', unit: 'so‘m/t', changePct: 0.68, publishedValue: null, sourceDay: null })
    expect(displayValue(parsed.rows[0], publishedBasis(parsed.rows))).toEqual({ value: '12419264.0693', unit: 'so‘m/t', published: false })
  })

  it('takes the published text, unit and day by name when the service gives them', () => {
    const [row] = parseRegionRows(
      regionsResult([[...TASHKENT, '12419.264069264069', 'so‘m/kg', '2026-11-25', '2026-11-18', '83.333333333332']], PUBLISHED),
    ).rows
    expect(row).toMatchObject({ publishedValue: '12419.264069264069', publishedUnit: 'so‘m/kg', sourceDay: '2026-11-25', previousSourceDay: '2026-11-18' })
    expect(displayValue(row, publishedBasis([row]))).toEqual({ value: '12419.264069264069', unit: 'so‘m/kg', published: true })
    expect(displayChange(row, true)).toMatchObject({ value: '83.333333333332', unit: 'so‘m/kg', basis: 'published', direction: 'up' })
  })

  it('is the districts’ benchmark only on their basis', () => {
    const snapshotOnly = parseRegionRows(regionsResult([TASHKENT])).rows[0]
    const withText: RegionObservation = parseRegionRows(
      regionsResult([[...TASHKENT, '12419.264069264069', 'so‘m/kg', '2026-11-25', '2026-11-18', '83.333333333332']], PUBLISHED),
    ).rows[0]
    const week = parseObservations(observationsResult()).filter((r) => r.period === '2026-11-23')
    // Districts in their published so‘m/kg: a region row in so‘m/t is not put beside them.
    expect(benchmarkOf(snapshotOnly, week, true)).toBeNull()
    expect(benchmarkOf(withText, week, true)?.value).toEqual({ value: '12419.264069264069', unit: 'so‘m/kg', published: true })
    // Districts in the snapshot unit: the region row's snapshot value, never its text.
    expect(benchmarkOf(withText, week, false)?.value).toEqual({ value: '12419264.0693', unit: 'so‘m/t', published: false })
    expect(benchmarkOf({ ...snapshotOnly, unit: 'so‘m/l' }, week, false)).toBeNull()
    expect(benchmarkOf({ ...withText, publishedUnit: 'so‘m/10 dona' }, week, true)).toBeNull()
    expect(benchmarkOf(undefined, week, true)).toBeNull()
    expect(benchmarkOf(withText, [], true)).toBeNull()
  })
})

describe('week names', () => {
  it('names a week by its seven days, across a month and a year end', () => {
    expect(formatWeekUz('2026-11-23')).toBe('23–29-noyabr 2026 haftasi')
    expect(formatWeekUz('2026-11-30')).toBe('30-noyabr – 6-dekabr 2026 haftasi')
    expect(formatWeekUz('2025-12-29')).toBe('29-dekabr 2025 – 4-yanvar 2026 haftasi')
    expect(formatWeekUz(null)).toBe('–')
  })
})
