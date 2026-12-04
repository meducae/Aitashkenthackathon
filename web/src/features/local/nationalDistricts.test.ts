import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { TASHKENT_DISTRICTS } from './districts.test-helpers'
import { insidePolygon, labelPoint, type AreaGeometry } from './geometry'
import { DISTRICT_FILES, NATIONAL_DISTRICTS } from './nationalDistricts'
import { UZBEKISTAN_REGIONS } from './regions'

interface FileFeature {
  properties: { osm_id: number; soato?: string }
  geometry: AreaGeometry
}

const files = Object.entries(DISTRICT_FILES).map(([region, file]) => {
  const bytes = readFileSync(fileURLToPath(new URL(`../../../public${file.url}`, import.meta.url)))
  return { region, file, bytes, features: (JSON.parse(bytes.toString('utf8')) as { features: FileFeature[] }).features }
})
const regionOf = (soato: string) => soato.slice(0, 4)

describe('national district key table', () => {
  it('lists every narx.stat.uz district code once, each in one of the 14 regions, each region with a file', () => {
    expect(NATIONAL_DISTRICTS).toHaveLength(206)
    expect(new Set(NATIONAL_DISTRICTS.map((d) => d.soato)).size).toBe(206)
    const regions = UZBEKISTAN_REGIONS.map((r) => r.soato).sort()
    expect([...new Set(NATIONAL_DISTRICTS.map((d) => regionOf(d.soato)))].sort()).toEqual(regions)
    expect(Object.keys(DISTRICT_FILES).sort()).toEqual(regions)
  })

  it('labels districts without «tumani» and keeps «sh.» on cities, so no two labels of a region are alike', () => {
    for (const d of NATIONAL_DISTRICTS) {
      expect(d.kind, d.soato).toBe(d.statName.endsWith(' shahri') ? 'city' : 'district')
      expect(d.label, d.soato).toBe(d.kind === 'city' ? `${d.statName.replace(/ shahri$/, '')} sh.` : d.statName.replace(/ tumani$/, ''))
    }
    const labels = NATIONAL_DISTRICTS.map((d) => `${regionOf(d.soato)} ${d.label}`)
    expect(new Set(labels).size).toBe(labels.length)
  })

  it('leaves exactly the five district-level cities that have no OSM boundary undrawn', () => {
    expect(NATIONAL_DISTRICTS.filter((d) => d.osmRelation === null).map((d) => d.statName)).toEqual([
      'Jizzax shahri',
      'Termiz shahri',
      'Shirin shahri',
      'Urganch shahri',
      'Xiva shahri',
    ])
    const relations = NATIONAL_DISTRICTS.flatMap((d) => (d.osmRelation === null ? [] : [d.osmRelation]))
    expect(new Set(relations).size).toBe(201)
  })

  it('agrees with the Tashkent table row for row', () => {
    const pick = (d: { soato: string; statName: string; label: string; osmRelation: number | null }) => [d.soato, d.statName, d.label, d.osmRelation]
    expect(NATIONAL_DISTRICTS.filter((d) => regionOf(d.soato) === '1726').map(pick)).toEqual(TASHKENT_DISTRICTS.map(pick))
  })
})

describe('region district files', () => {
  it('match their recorded sha256 byte for byte', () => {
    for (const { region, file, bytes } of files) expect(createHash('sha256').update(bytes).digest('hex'), region).toBe(file.sha256)
  })

  it('hold exactly their region’s drawn districts, each tagged with its own code', () => {
    for (const { region, features } of files) {
      const drawn = NATIONAL_DISTRICTS.filter((d) => regionOf(d.soato) === region && d.osmRelation !== null)
      expect(features.map((f) => f.properties.osm_id).sort(), region).toEqual(drawn.map((d) => d.osmRelation).sort())
      const codeOf = new Map(drawn.map((d) => [d.osmRelation, d.soato]))
      for (const f of features) if (f.properties.soato !== undefined) expect(f.properties.soato).toBe(codeOf.get(f.properties.osm_id))
    }
  })

  it('put every label point inside its own district', () => {
    for (const { features } of files) {
      for (const { geometry, properties } of features) {
        const point = labelPoint(geometry)
        const parts = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
        expect(parts.some((p) => insidePolygon(point, p)), String(properties.osm_id)).toBe(true)
      }
    }
  })
})
