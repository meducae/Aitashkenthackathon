/**
 * The Tashkent city district boundary file, the OpenStreetMap attribution of every boundary file, and the name
 * normalisation of the district join. The districts themselves (SOATO code → OpenStreetMap relation) come from the
 * national index (`nationalDistricts.ts`, `districtIndex.ts`); the provenance table of the 12 Tashkent districts the
 * tests check it against is `districts.test-helpers.ts`.
 */
export const BOUNDARIES_URL = '/geo/toshkent-tumanlari.osm.geojson'
export const BOUNDARIES_SHA256 = 'f0d063261483887bebb7be1b49b712b091140e2a7fdf76660ca4f07beadee509'
export const BOUNDARIES_ATTRIBUTION = '© OpenStreetMap contributors'
export const BOUNDARIES_LICENCE_URL = 'https://www.openstreetmap.org/copyright'

/** One apostrophe form (‘ ’ ' ʻ ʼ ` → ‘) and single spaces; nothing else is changed. */
export function normalizeName(name: string): string {
  return name.replace(/[‘’'ʻʼ`]/g, '‘').replace(/\s+/g, ' ').trim()
}
