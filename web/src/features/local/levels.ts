/**
 * The level a selection shows (directive 09 §11, NARX-NAZORATI §12): the republic, a region, or a district inside its
 * region; and what the link asked for that cannot be shown, so the page says so instead of quietly showing something
 * else. The region is the `viloyat` code, else the district code's own region (its first four digits).
 */
import { districtBySoato, regionCode, type DistrictKey } from './districtIndex'
import { linkText } from './format'
import { regionBySoato, type RegionKey } from './regions'
import type { LocalSelection, RejectedSelection } from './selection'

/**
 * malformed: not a code at all; unknown: a code that no region, or no district of the region shown, has; region: a
 * district that is not shown because the link's region could not be shown.
 */
export interface LinkProblem {
  kind: 'malformed' | 'unknown' | 'region'
  /** The link's value, verbatim (shown through `linkText`, never sent to a service). */
  value: string
}

export interface LevelView {
  /** The region shown; null: the republic. */
  region: RegionKey | null
  /** The district selected inside it; null: none. */
  district: DistrictKey | null
  regionProblem: LinkProblem | null
  districtProblem: LinkProblem | null
}

export function resolveLevel(
  selection: Pick<LocalSelection, 'region' | 'soato'>,
  rejected: Pick<RejectedSelection, 'region' | 'soato'>,
): LevelView {
  let region: RegionKey | null = null
  let regionProblem: LinkProblem | null = null
  if (rejected.region) {
    regionProblem = { kind: 'malformed', value: rejected.region }
  } else if (selection.region) {
    region = regionBySoato(selection.region)
    if (!region) regionProblem = { kind: 'unknown', value: selection.region }
  } else if (selection.soato) {
    region = regionBySoato(regionCode(selection.soato))
  }

  let district: DistrictKey | null = null
  let districtProblem: LinkProblem | null = null
  if (rejected.soato) {
    districtProblem = { kind: 'malformed', value: rejected.soato }
  } else if (selection.soato) {
    const key = districtBySoato(selection.soato)
    if (regionProblem) districtProblem = { kind: 'region', value: selection.soato }
    else if (!key || !region || regionCode(key.soato) !== region.soato) districtProblem = { kind: 'unknown', value: selection.soato }
    else district = key
  }
  return { region, district, regionProblem, districtProblem }
}

/** One line for each place the link names that cannot be shown: what was asked, and what is shown instead. */
export function placeLines(view: LevelView): string[] {
  const lines: string[] = []
  const region = view.regionProblem
  if (region) {
    lines.push(
      region.kind === 'malformed'
        ? `Havoladagi «${linkText(region.value)}» hudud kodi emas: respublika ko‘rsatilmoqda.`
        : `«${linkText(region.value)}» kodi hududlar ro‘yxatida yo‘q: respublika ko‘rsatilmoqda.`,
    )
  }
  const district = view.districtProblem
  if (district) {
    const code = `«${linkText(district.value)}»`
    lines.push(
      district.kind === 'malformed'
        ? `Havoladagi ${code} tuman kodi emas: hech qaysi tuman tanlanmagan.`
        : district.kind === 'region'
          ? `${code} tumani ko‘rsatilmadi: havoladagi hudud topilmadi.`
          : view.region
            ? `${code} kodi ${view.region.statName} tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.`
            : `${code} kodi tumanlar ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.`,
    )
  }
  return lines
}
