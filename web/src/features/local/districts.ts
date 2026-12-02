/**
 * Tashkent city districts: SOATO code → OpenStreetMap relation. Observations join the map by SOATO code; names are
 * labels only (the sources spell them differently: «Sirg‘ali tumani» in narx.stat.uz, «Sergeli tumani» in OSM).
 *
 * - `soato` and `statName`: the narx.stat.uz files' `saoto` and `hudud` columns (daraja = tuman, viloyat = Toshkent
 *   shahri), first seen in `narxtahlil-2026-11-25.csv` (sha256 6da1e8441ca08dd54f17ed24cf755c02c8b3a2231aa8b01e141ee4cfd70372d1)
 *   at the line given. The 11 pre-2020 codes agree with OCHA COD-AB ADM2_PCODE (UZ26262 … UZ26294 ↔ 1726262 …
 *   1726294); Yangihayot (2020) is not in COD-AB.
 * - `osmRelation`, `osmVersion`, `osmName`: the relation in `public/geo/toshkent-tumanlari.osm.geojson` (see
 *   `public/geo/PROVENANCE.md`). OSM carries no `ref:soato` tag on these relations.
 * - `legacyNames`: the bare names of the older narxtahlil.uz extract (`data/reference/tuman-kuzatuv.csv`, quarantined),
 *   which has no codes.
 *
 * A row without a code (narx.stat.uz rows until the snapshot carries `soato`, contract 2.4.0) joins by name: the stat
 * agency's own spelling, the bare label or a legacy name, exactly, after one apostrophe form and single spaces.
 */
export interface DistrictKey {
  soato: string
  /** Display label (the stat agency's spelling without «tumani»). */
  label: string
  statName: string
  statLine: number
  osmRelation: number
  osmVersion: number
  osmName: string
  legacyNames: readonly string[]
}

export const BOUNDARIES_URL = '/geo/toshkent-tumanlari.osm.geojson'
export const BOUNDARIES_SHA256 = 'f0d063261483887bebb7be1b49b712b091140e2a7fdf76660ca4f07beadee509'
export const BOUNDARIES_ATTRIBUTION = '© OpenStreetMap contributors'
export const BOUNDARIES_LICENCE_URL = 'https://www.openstreetmap.org/copyright'

export const TASHKENT_DISTRICTS: readonly DistrictKey[] = [
  { soato: '1726262', label: 'Uchtepa', statName: 'Uchtepa tumani', statLine: 125, osmRelation: 2434059, osmVersion: 55, osmName: 'Uchtepa Tumani', legacyNames: ['Uchtepa'] },
  { soato: '1726264', label: 'Bektemir', statName: 'Bektemir tumani', statLine: 126, osmRelation: 2447560, osmVersion: 51, osmName: 'Bektemir Tumani', legacyNames: ['Bektemir'] },
  { soato: '1726266', label: 'Yunusobod', statName: 'Yunusobod tumani', statLine: 127, osmRelation: 2448072, osmVersion: 51, osmName: 'Yunusobod Tumani', legacyNames: ['Yunusobod'] },
  { soato: '1726269', label: 'Mirzo Ulug‘bek', statName: 'Mirzo Ulug‘bek tumani', statLine: 128, osmRelation: 5620904, osmVersion: 59, osmName: 'Mirzo Ulug‘bek Tumani', legacyNames: ['Mirzo Ulug‘bek'] },
  { soato: '1726273', label: 'Mirobod', statName: 'Mirobod tumani', statLine: 129, osmRelation: 2447634, osmVersion: 97, osmName: 'Mirobod Tumani', legacyNames: ['Mirobod'] },
  { soato: '1726277', label: 'Shayxontoxur', statName: 'Shayxontoxur tumani', statLine: 130, osmRelation: 2439529, osmVersion: 118, osmName: 'Shayhontohur Tumani', legacyNames: ['Shayxontohur'] },
  { soato: '1726280', label: 'Olmazor', statName: 'Olmazor tumani', statLine: 131, osmRelation: 2441651, osmVersion: 82, osmName: 'Olmazor Tumani', legacyNames: ['Olmazor'] },
  { soato: '1726283', label: 'Sirg‘ali', statName: 'Sirg‘ali tumani', statLine: 132, osmRelation: 2447546, osmVersion: 38, osmName: 'Sergeli tumani', legacyNames: ['Sergeli'] },
  { soato: '1726287', label: 'Yakkasaroy', statName: 'Yakkasaroy tumani', statLine: 133, osmRelation: 2443769, osmVersion: 61, osmName: 'Yakkasaroy Tumani', legacyNames: ['Yakkasaroy'] },
  { soato: '1726290', label: 'Yashnobod', statName: 'Yashnobod tumani', statLine: 134, osmRelation: 1751444, osmVersion: 128, osmName: 'Yashnobod Tumani', legacyNames: ['Yashnobod'] },
  { soato: '1726292', label: 'Yangihayot', statName: 'Yangihayot tumani', statLine: 6228, osmRelation: 12030887, osmVersion: 16, osmName: 'Yangi hayot Tumani', legacyNames: ['Yangihayot'] },
  { soato: '1726294', label: 'Chilonzor', statName: 'Chilonzor tumani', statLine: 135, osmRelation: 2441810, osmVersion: 88, osmName: 'Chilonzor Tumani', legacyNames: ['Chilonzor'] },
]

const BY_SOATO = new Map(TASHKENT_DISTRICTS.map((d) => [d.soato, d]))
const BY_RELATION = new Map(TASHKENT_DISTRICTS.map((d) => [d.osmRelation, d]))
/** One apostrophe form (‘ ’ ' ʻ ʼ ` → ‘) and single spaces; nothing else is changed. */
export function normalizeName(name: string): string {
  return name.replace(/[‘’'ʻʼ`]/g, '‘').replace(/\s+/g, ' ').trim()
}

const BY_NAME = new Map(
  TASHKENT_DISTRICTS.flatMap((d) => [d.statName, d.label, ...d.legacyNames].map((n) => [normalizeName(n), d] as const)),
)

export function districtBySoato(soato: string | null | undefined): DistrictKey | null {
  return (soato && BY_SOATO.get(soato)) || null
}

export function districtByRelation(relation: number): DistrictKey | null {
  return BY_RELATION.get(relation) ?? null
}

/**
 * The district of an observation row: by its SOATO code when it has one (a code that is not a Tashkent district gives
 * null, never a name match); otherwise by its exact name (see above).
 */
export function districtForRow(row: { soato: string | null; district: string }): DistrictKey | null {
  if (row.soato) return districtBySoato(row.soato)
  return BY_NAME.get(normalizeName(row.district)) ?? null
}
