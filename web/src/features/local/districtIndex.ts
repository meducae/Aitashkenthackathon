/**
 * The national district index over the generated key table (`nationalDistricts.ts`, 206 narx.stat.uz codes): a district
 * by SOATO code or OSM relation, the districts and the boundary file of one region, and the join of an observation row
 * to a district of one region. Observations join by SOATO code; a row without a code (a snapshot before contract
 * 2.4.0) joins by the stat agency's exact name or the bare label within the region, after one apostrophe form and
 * single spaces (`normalizeName`). A code never falls back to a name.
 */
import { normalizeName } from './districts'
import { DISTRICT_FILES, NATIONAL_DISTRICTS, type DistrictFile, type NationalDistrict } from './nationalDistricts'

/** A district of the workspace; `osmRelation` null: a district-level city without an OSM boundary (listed, never drawn). */
export type DistrictKey = NationalDistrict

/** The region (4-digit SOATO) of a district code: its first four digits (1703202 → 1703). */
export function regionCode(soato: string): string {
  return soato.slice(0, 4)
}

const BY_SOATO = new Map(NATIONAL_DISTRICTS.map((d) => [d.soato, d]))
const BY_RELATION = new Map(NATIONAL_DISTRICTS.flatMap((d) => (d.osmRelation === null ? [] : [[d.osmRelation, d] as const])))
const BY_REGION = new Map<string, DistrictKey[]>()
const BY_NAME = new Map<string, Map<string, DistrictKey>>()
for (const d of NATIONAL_DISTRICTS) {
  const region = regionCode(d.soato)
  BY_REGION.set(region, [...(BY_REGION.get(region) ?? []), d])
  const names = BY_NAME.get(region) ?? new Map<string, DistrictKey>()
  for (const name of [d.statName, d.label]) names.set(normalizeName(name), d)
  BY_NAME.set(region, names)
}

export function districtBySoato(soato: string | null | undefined): DistrictKey | null {
  return (soato && BY_SOATO.get(soato)) || null
}

export function districtByRelation(relation: number): DistrictKey | null {
  return BY_RELATION.get(relation) ?? null
}

/** The districts of a region, in the stat agency's line order; none for an unknown region. */
export function districtsOf(region: string | null | undefined): readonly DistrictKey[] {
  return (region && BY_REGION.get(region)) || []
}

/** The region's boundary file (Toshkent shahri's own, the others from `public/geo/tumanlar/`). */
export function districtFile(region: string | null | undefined): DistrictFile | null {
  return (region && DISTRICT_FILES[region]) || null
}

/**
 * The district of an observation row within one region: by its SOATO code when it has one (a code outside the region
 * gives null, never a name match); otherwise by its exact name.
 */
export function districtForRow(row: { soato: string | null; district: string }, region: string): DistrictKey | null {
  if (row.soato) {
    const key = districtBySoato(row.soato)
    return key && regionCode(key.soato) === region ? key : null
  }
  return BY_NAME.get(region)?.get(normalizeName(row.district)) ?? null
}

/** Every name the join accepts per region, for the test that no two districts share one. */
export function joinNames(region: string): ReadonlyMap<string, DistrictKey> {
  return BY_NAME.get(region) ?? new Map()
}
