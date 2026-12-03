import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { BOUNDARIES_SHA256, BOUNDARIES_URL, normalizeName } from './districts'
import { TASHKENT_DISTRICTS } from './districts.test-helpers'
import { districtByRelation, districtBySoato, districtFile, districtForRow, districtsOf, joinNames, regionCode } from './districtIndex'
import { NATIONAL_DISTRICTS } from './nationalDistricts'
import { UZBEKISTAN_REGIONS } from './regions'
import { bounds, insidePolygon, labelPoint, type AreaGeometry } from './geometry'
import { resolvePeriod, stepPeriod } from './selection'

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

  it('joins a row by code first, by exact name only without one, and only within the region shown', () => {
    expect(districtForRow({ soato: '1726294', district: 'Yashnobod tumani' }, '1726')?.label).toBe('Chilonzor')
    expect(districtForRow({ soato: '1703202', district: 'Yashnobod tumani' }, '1726')).toBeNull()
    expect(districtForRow({ soato: '1703202', district: 'Yashnobod tumani' }, '1703')?.soato).toBe('1703202')
    expect(districtForRow({ soato: null, district: 'Sirg‘ali tumani' }, '1726')?.soato).toBe('1726283')
    expect(districtForRow({ soato: null, district: "Sirg'ali  tumani" }, '1726')?.soato).toBe('1726283')
    expect(districtForRow({ soato: null, district: 'Yashnobod' }, '1726')?.soato).toBe('1726290')
    expect(districtForRow({ soato: null, district: 'Yashnobod tumani' }, '1703')).toBeNull()
    expect(districtForRow({ soato: null, district: 'Yashnobod shahri' }, '1726')).toBeNull()
    expect(normalizeName(' Mirzo  Ulugʻbek tumani ')).toBe('Mirzo Ulug‘bek tumani')
  })
})

describe('national district index', () => {
  it('gives every region its districts and its boundary file, and nothing for an unknown region', () => {
    for (const region of UZBEKISTAN_REGIONS) {
      expect(districtsOf(region.soato).length, region.soato).toBeGreaterThan(0)
      expect(districtsOf(region.soato).every((d) => regionCode(d.soato) === region.soato)).toBe(true)
      expect(districtFile(region.soato)?.url, region.soato).toMatch(/\.osm\.geojson$/)
    }
    expect(UZBEKISTAN_REGIONS.reduce((n, r) => n + districtsOf(r.soato).length, 0)).toBe(206)
    expect(districtFile('1726')).toEqual({ url: BOUNDARIES_URL, sha256: BOUNDARIES_SHA256 })
    expect(districtsOf('1799')).toEqual([])
    expect(districtFile('1799')).toBeNull()
    expect(districtsOf(null)).toEqual([])
  })

  it('looks a district up by code and by relation across the country; a city without a boundary has no relation', () => {
    expect(districtBySoato('1703202')?.statName).toMatch(/tumani$/)
    expect(districtBySoato('1799999')).toBeNull()
    expect(districtByRelation(districtBySoato('1703202')!.osmRelation!)?.soato).toBe('1703202')
    expect(NATIONAL_DISTRICTS.filter((d) => d.osmRelation === null).every((d) => districtBySoato(d.soato)?.osmRelation === null)).toBe(true)
  })

  it('lets each name of the join reach exactly its own district within its region', () => {
    for (const d of NATIONAL_DISTRICTS) {
      const names = joinNames(regionCode(d.soato))
      expect(names.get(normalizeName(d.statName)), d.statName).toBe(d)
      expect(names.get(normalizeName(d.label)), d.label).toBe(d)
    }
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

describe('periods', () => {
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
