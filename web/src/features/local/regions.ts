/**
 * The 14 first-level units of Uzbekistan: SOATO code → OpenStreetMap relation, for the national heat view (RegionMap).
 *
 * - `soato`, `statName`, `statLine`: the narx.stat.uz files' `saoto` and `hudud` columns (daraja = viloyat), first line
 *   of each region in `narxtahlil-2026-11-25.csv` (sha256 6da1e8441ca08dd54f17ed24cf755c02c8b3a2231aa8b01e141ee4cfd70372d1).
 *   These are the files' `viloyat_saoto` codes.
 * - `regionId`: the server's region id (`server/src/xray/modules/sources/regions.py`), paired through ISO 3166-2.
 * - `iso`, `osmRelation`, `osmVersion`, `osmName`, `wikidata`: the relation in
 *   `public/geo/uzbekiston-viloyatlari.osm.geojson`, paired by name and checked as `public/geo/PROVENANCE.md` records.
 */
export interface RegionKey {
  soato: string
  /** Display label (the stat agency's spelling; «viloyati» dropped except for the two Toshkent units). */
  label: string
  statName: string
  statLine: number
  regionId: string
  iso: string
  osmRelation: number
  osmVersion: number
  osmName: string
  wikidata: string
}

export const REGION_BOUNDARIES_URL = '/geo/uzbekiston-viloyatlari.osm.geojson'
export const REGION_BOUNDARIES_SHA256 = '4a9669bd914d84d135b25e271af9f4a571e1595f6cc92a631f97c5de34146697'

export const UZBEKISTAN_REGIONS: readonly RegionKey[] = [
  { soato: '1703', label: 'Andijon', statName: 'Andijon viloyati', statLine: 2, regionId: 'andijon', iso: 'UZ-AN', osmRelation: 178016, osmVersion: 60, osmName: "Andijon Viloyati", wikidata: 'Q487384' },
  { soato: '1706', label: 'Buxoro', statName: 'Buxoro viloyati', statLine: 19, regionId: 'buxoro', iso: 'UZ-BU', osmRelation: 1670973, osmVersion: 57, osmName: "Buxoro Viloyati", wikidata: 'Q487372' },
  { soato: '1708', label: 'Jizzax', statName: 'Jizzax viloyati', statLine: 33, regionId: 'jizzax', iso: 'UZ-JI', osmRelation: 196254, osmVersion: 106, osmName: "Jizzax Viloyati", wikidata: 'Q488811' },
  { soato: '1710', label: 'Qashqadaryo', statName: 'Qashqadaryo viloyati', statLine: 44, regionId: 'qashqadaryo', iso: 'UZ-QA', osmRelation: 1670974, osmVersion: 62, osmName: "Qashqadaryo Viloyati", wikidata: 'Q487577' },
  { soato: '1712', label: 'Navoiy', statName: 'Navoiy viloyati', statLine: 60, regionId: 'navoiy', iso: 'UZ-NW', osmRelation: 196246, osmVersion: 66, osmName: "Navoiy Viloyati", wikidata: 'Q487570' },
  { soato: '1714', label: 'Namangan', statName: 'Namangan viloyati', statLine: 71, regionId: 'namangan', iso: 'UZ-NG', osmRelation: 178017, osmVersion: 83, osmName: "Namangan Viloyati", wikidata: 'Q474876' },
  { soato: '1718', label: 'Samarqand', statName: 'Samarqand viloyati', statLine: 84, regionId: 'samarqand', iso: 'UZ-SA', osmRelation: 196249, osmVersion: 65, osmName: "Samarqand Viloyati", wikidata: 'Q487532' },
  { soato: '1722', label: 'Surxondaryo', statName: 'Surxondaryo viloyati', statLine: 101, regionId: 'surxondaryo', iso: 'UZ-SU', osmRelation: 196248, osmVersion: 72, osmName: "Surxondaryo Viloyati", wikidata: 'Q487537' },
  { soato: '1724', label: 'Sirdaryo', statName: 'Sirdaryo viloyati', statLine: 117, regionId: 'sirdaryo', iso: 'UZ-SI', osmRelation: 196253, osmVersion: 78, osmName: "Sirdaryo Viloyati", wikidata: 'Q487547' },
  { soato: '1726', label: 'Toshkent shahri', statName: 'Toshkent shahri', statLine: 124, regionId: 'toshkent_shahri', iso: 'UZ-TK', osmRelation: 2216724, osmVersion: 121, osmName: "Toshkent", wikidata: 'Q269' },
  { soato: '1727', label: 'Toshkent viloyati', statName: 'Toshkent viloyati', statLine: 136, regionId: 'toshkent_viloyati', iso: 'UZ-TO', osmRelation: 196251, osmVersion: 239, osmName: "Toshkent Viloyati", wikidata: 'Q487585' },
  { soato: '1730', label: 'Farg‘ona', statName: 'Farg‘ona viloyati', statLine: 153, regionId: 'fargona', iso: 'UZ-FA', osmRelation: 178018, osmVersion: 83, osmName: "Farg'ona Viloyati", wikidata: 'Q487089' },
  { soato: '1733', label: 'Xorazm', statName: 'Xorazm viloyati', statLine: 173, regionId: 'xorazm', iso: 'UZ-XO', osmRelation: 196242, osmVersion: 60, osmName: "Xorazm Viloyati", wikidata: 'Q487561' },
  { soato: '1735', label: 'Qoraqalpog‘iston', statName: 'Qoraqalpog‘iston Respublikasi', statLine: 185, regionId: 'qoraqalpogiston', iso: 'UZ-QR', osmRelation: 196241, osmVersion: 100, osmName: "Qaraqalpaqstan Respublikası", wikidata: 'Q484245' },
]

const BY_SOATO = new Map(UZBEKISTAN_REGIONS.map((r) => [r.soato, r]))
const BY_RELATION = new Map(UZBEKISTAN_REGIONS.map((r) => [r.osmRelation, r]))
const BY_REGION_ID = new Map(UZBEKISTAN_REGIONS.map((r) => [r.regionId, r]))

export function regionBySoato(soato: string | null | undefined): RegionKey | null {
  return (soato && BY_SOATO.get(soato)) || null
}

export function regionByRelation(relation: number): RegionKey | null {
  return BY_RELATION.get(relation) ?? null
}

/** The server's region id (e.g. `toshkent_shahri`) to its SOATO code, for hosts whose rows carry region ids. */
export function soatoByRegionId(regionId: string | null | undefined): string | null {
  return regionByRegionId(regionId)?.soato ?? null
}

/** The server's region id (e.g. `toshkent_shahri`) to its key. */
export function regionByRegionId(regionId: string | null | undefined): RegionKey | null {
  return (regionId && BY_REGION_ID.get(regionId)) || null
}
