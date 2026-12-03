import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { insidePolygon, labelPoint, type AreaGeometry } from './geometry'
import { REGION_BOUNDARIES_SHA256, REGION_BOUNDARIES_URL, UZBEKISTAN_REGIONS, regionByRegionId, regionByRelation, regionBySoato } from './regions'

const file = fileURLToPath(new URL(`../../../public${REGION_BOUNDARIES_URL}`, import.meta.url))
const bytes = readFileSync(file)
const boundaries = JSON.parse(bytes.toString('utf8')) as {
  features: { properties: { soato: string; osm_id: number }; geometry: AreaGeometry }[]
}

describe('region key table', () => {
  it('has the 14 units with distinct codes, relations, ISO codes and server region ids', () => {
    expect(UZBEKISTAN_REGIONS).toHaveLength(14)
    for (const field of ['soato', 'osmRelation', 'iso', 'regionId', 'wikidata'] as const) {
      expect(new Set(UZBEKISTAN_REGIONS.map((r) => r[field])).size).toBe(14)
    }
    expect(UZBEKISTAN_REGIONS.every((r) => /^17\d{2}$/.test(r.soato))).toBe(true)
    expect(regionBySoato('1726')?.label).toBe('Toshkent shahri')
    expect(regionBySoato('1727')?.label).toBe('Toshkent viloyati')
    expect(regionByRelation(2216724)?.soato).toBe('1726')
    expect(regionByRegionId('qoraqalpogiston')?.soato).toBe('1735')
    expect(regionBySoato('1726290')).toBeNull()
  })

  it('matches the stored boundary file byte for byte, code for code and relation for relation', () => {
    expect(createHash('sha256').update(bytes).digest('hex')).toBe(REGION_BOUNDARIES_SHA256)
    expect(boundaries.features).toHaveLength(14)
    for (const f of boundaries.features) {
      expect(regionBySoato(f.properties.soato)?.osmRelation).toBe(f.properties.osm_id)
    }
  })

  it('puts each region’s label point inside its own polygon and no other', () => {
    const polygons = (g: AreaGeometry) => (g.type === 'Polygon' ? [g.coordinates] : g.coordinates)
    for (const f of boundaries.features) {
      const point = labelPoint(f.geometry)
      const hits = boundaries.features.filter((other) => polygons(other.geometry).some((p) => insidePolygon(point, p)))
      expect(hits.map((h) => h.properties.soato)).toEqual([f.properties.soato])
    }
  })
})
