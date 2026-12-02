import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { BOUNDARIES_SHA256, BOUNDARIES_URL, TASHKENT_DISTRICTS, districtByRelation, districtBySoato, districtForRow, normalizeName } from './districts'
import { bounds, insidePolygon, labelPoint, type AreaGeometry } from './geometry'
import { isCalendarDay, localHref, parseLocalSelection, rejectedParams, resolvePeriod, stepPeriod, toLocalParams } from './selection'

const file = fileURLToPath(new URL(`../../../public${BOUNDARIES_URL}`, import.meta.url))
const bytes = readFileSync(file)
const boundaries = JSON.parse(bytes.toString('utf8')) as {
  features: { properties: { osm_id: number; osm_type: string }; geometry: AreaGeometry }[]
}

describe('district key table', () => {
  it('has 12 distinct SOATO codes and relations', () => {
    expect(TASHKENT_DISTRICTS).toHaveLength(12)
    expect(new Set(TASHKENT_DISTRICTS.map((d) => d.soato)).size).toBe(12)
    expect(new Set(TASHKENT_DISTRICTS.map((d) => d.osmRelation)).size).toBe(12)
    expect(districtBySoato('1726290')?.label).toBe('Yashnobod')
    expect(districtByRelation(1751444)?.soato).toBe('1726290')
  })

  it('matches the stored boundary file byte for byte and relation for relation', () => {
    expect(createHash('sha256').update(bytes).digest('hex')).toBe(BOUNDARIES_SHA256)
    expect(boundaries.features.every((f) => f.properties.osm_type === 'relation')).toBe(true)
    expect(boundaries.features.map((f) => f.properties.osm_id).sort()).toEqual(TASHKENT_DISTRICTS.map((d) => d.osmRelation).sort())
  })

  it('joins a row by code first, by exact name only without one', () => {
    expect(districtForRow({ soato: '1726294', district: 'Yashnobod tumani' })?.label).toBe('Chilonzor')
    expect(districtForRow({ soato: '1703202', district: 'Yashnobod tumani' })).toBeNull()
    expect(districtForRow({ soato: null, district: 'Sirg‘ali tumani' })?.soato).toBe('1726283')
    expect(districtForRow({ soato: null, district: "Sirg'ali  tumani" })?.soato).toBe('1726283')
    expect(districtForRow({ soato: null, district: 'Yashnobod' })?.soato).toBe('1726290')
    expect(districtForRow({ soato: null, district: 'Yashnobod shahri' })).toBeNull()
    expect(normalizeName(' Mirzo  Ulugʻbek tumani ')).toBe('Mirzo Ulug‘bek tumani')
  })
})

describe('label points', () => {
  it('fall inside their own district for all 12 contours', () => {
    for (const feature of boundaries.features) {
      const point = labelPoint(feature.geometry)
      const parts = feature.geometry.type === 'Polygon' ? [feature.geometry.coordinates] : feature.geometry.coordinates
      expect(parts.some((p) => insidePolygon(point, p)), String(feature.properties.osm_id)).toBe(true)
    }
  })

  it('bound Tashkent city', () => {
    const [w, s, e, n] = bounds(boundaries.features.map((f) => f.geometry))
    expect(w).toBeGreaterThan(69)
    expect(e).toBeLessThan(69.6)
    expect(s).toBeGreaterThan(41.1)
    expect(n).toBeLessThan(41.5)
  })
})

describe('selection', () => {
  it('reads valid parameters and drops anything else', () => {
    const s = parseLocalSelection(new URLSearchParams('mahsulot=sugar~0c1d2e3f&davr=2026-11-16&tuman=1726294&eval=1'))
    expect(s).toEqual({ productKey: 'sugar~0c1d2e3f', period: '2026-11-16', soato: '1726294', synthetic: true })
    const bad = new URLSearchParams('mahsulot=<x>&davr=16.11.2026&tuman=yashnobod&eval=yes')
    expect(parseLocalSelection(bad)).toEqual({ productKey: null, period: null, soato: null, synthetic: false })
    // Kept verbatim so the page can say what the link asked for, instead of quietly showing something else.
    expect(rejectedParams(bad)).toEqual({ productKey: '<x>', period: '16.11.2026', soato: 'yashnobod' })
    expect(rejectedParams(new URLSearchParams('mahsulot=sugar~0c1d2e3f&davr=2026-11-16&tuman=1726294'))).toEqual({
      productKey: null,
      period: null,
      soato: null,
    })
    expect(rejectedParams(new URLSearchParams('mahsulot=&davr='))).toEqual({ productKey: null, period: null, soato: null })
  })

  it('takes only real calendar days as periods', () => {
    expect(isCalendarDay('2026-11-23')).toBe(true)
    expect(isCalendarDay('2024-02-29')).toBe(true)
    for (const day of ['2026-13-45', '2026-02-30', '2025-02-29', '2026-11-31', '2026-1-05', '20261123']) expect(isCalendarDay(day)).toBe(false)
    expect(parseLocalSelection(new URLSearchParams('davr=2026-13-45')).period).toBeNull()
    expect(rejectedParams(new URLSearchParams('davr=2026-13-45')).period).toBe('2026-13-45')
  })

  it('round-trips through the URL and links from other screens', () => {
    const s = { productKey: 'sugar~0c1d2e3f', period: '2026-11-23', soato: '1726290', synthetic: false }
    expect(parseLocalSelection(toLocalParams(s))).toEqual(s)
    expect(localHref({ soato: '1726290', period: '2026-11-23' })).toBe('/hududlar?davr=2026-11-23&tuman=1726290')
    expect(localHref({})).toBe('/hududlar')
  })

  it('moves between observed periods only', () => {
    const periods = ['2026-10-05', '2026-10-19', '2026-11-23']
    expect(resolvePeriod('2026-10-12', periods)).toBe('2026-11-23')
    expect(resolvePeriod('2026-10-19', periods)).toBe('2026-10-19')
    expect(stepPeriod(periods, '2026-11-23', -1)).toBe('2026-10-19')
    expect(stepPeriod(periods, '2026-10-05', -1)).toBe('2026-10-05')
    expect(stepPeriod(periods, null, 1)).toBe('2026-11-23')
    expect(stepPeriod([], null, 1)).toBeNull()
  })
})
