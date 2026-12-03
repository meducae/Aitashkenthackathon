import { describe, expect, it } from 'vitest'
import { decimalSign, decimalsEqual, isDecimal, normalizeDecimal, numberToDecimal, subtractDecimal } from './decimal'
import { observationsResult, SOURCE_ROWS } from './fixtures.test-helpers'
import { DIRECTION_MARK, ROUNDING_RULE, changeSpoken, exactText, formatChange, formatDayMonthUz, formatDayUz, formatPrice, linkText } from './format'
import {
  LEVEL_CLASSES,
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
} from './model'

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
    expect(exactText('-83.333333333334')).toBe('−83.333333333334')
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

  it('falls back to the snapshot change and never computes one itself', () => {
    const noPublished: DistrictObservation = { ...yashnobod, publishedChange: null }
    expect(displayChange(noPublished)).toMatchObject({ value: '-83333.3333', unit: 'so‘m/t', basis: 'snapshot' })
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
    expect([...observationsAt(rows, '2026-11-23').keys()].sort()).toEqual(['1726273', '1726290', '1726294'])
    const named = parseObservations(observationsResult({ withoutSoato: true }))
    expect([...observationsAt(named, '2026-11-23').keys()].sort()).toEqual(['1726273', '1726290', '1726294'])
    expect(unmatchedRows(named)).toEqual([])
  })

  it('never maps a non-Tashkent code by its name', () => {
    const outside = { ...yashnobod, soato: '1703202' }
    expect(observationsAt([outside], '2026-11-23').size).toBe(0)
    expect(unmatchedRows([outside])).toHaveLength(1)
  })

  it('lists observed periods and one district’s series in order', () => {
    expect(periodsOf(rows)).toEqual(['2026-11-09', '2026-11-16', '2026-11-23'])
    expect(seriesOf(rows, '1726290').map((r) => r.publishedValue)).toEqual(['13000', '13000', '12916.666666666666'])
    expect(seriesOf(rows, null)).toEqual([])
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

