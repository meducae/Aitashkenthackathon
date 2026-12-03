/**
 * The level the terminal state shows (directive 09 §11, NARX-NAZORATI §12): the republic, a region, or a district inside
 * its region; and what the link asked for that cannot be shown, so the page says so instead of quietly showing something
 * else. The terminal state has already dropped what does not parse (a `region` that is not four digits, a `district`
 * that is not seven, a district outside the `region` given) and set a district's region from its code.
 */
import { districtBySoato, regionCode, type DistrictKey } from './districtIndex'
import { linkText } from './format'
import { regionBySoato, type RegionKey } from './regions'

/**
 * unknown: a code that no region, or no district of the region shown, has; region: a district that is not shown because
 * its region could not be shown.
 */
export interface LinkProblem {
  kind: 'unknown' | 'region'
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

export function resolveLevel(place: { region: string | null; district: string | null }): LevelView {
  const asked = place.region ?? (place.district ? regionCode(place.district) : null)
  const region = asked ? regionBySoato(asked) : null
  const regionProblem: LinkProblem | null = asked && !region ? { kind: 'unknown', value: asked } : null

  let district: DistrictKey | null = null
  let districtProblem: LinkProblem | null = null
  if (place.district) {
    const key = districtBySoato(place.district)
    if (regionProblem) districtProblem = { kind: 'region', value: place.district }
    else if (!key || !region || regionCode(key.soato) !== region.soato) districtProblem = { kind: 'unknown', value: place.district }
    else district = key
  }
  return { region, district, regionProblem, districtProblem }
}

/** One line for each place the link names that cannot be shown: what was asked, and what is shown instead. */
export function placeLines(view: LevelView): string[] {
  const lines: string[] = []
  const region = view.regionProblem
  if (region) lines.push(`«${linkText(region.value)}» kodi hududlar ro‘yxatida yo‘q: respublika ko‘rsatilmoqda.`)
  const district = view.districtProblem
  if (district) {
    const code = `«${linkText(district.value)}»`
    lines.push(
      district.kind === 'region'
        ? `${code} tumani ko‘rsatilmadi: havoladagi hudud topilmadi.`
        : view.region
          ? `${code} kodi ${view.region.statName} tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.`
          : `${code} kodi tumanlar ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.`,
    )
  }
  return lines
}
