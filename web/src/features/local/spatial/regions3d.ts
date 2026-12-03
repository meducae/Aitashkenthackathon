/**
 * The 3D map's values (pure): each region's height from |price change| (linear from zero, never negative: §7), the
 * change's sign for the colour, and its label texts. Observed rows only; a region without a row is left out (no
 * height, «ma’lumot yo‘q»).
 */
import { formatPercent } from '../../../lib/format'
import { DIRECTION_WORD, formatPrice } from '../format'
import { displayValue, publishedBasis, type RegionObservation } from '../model'

/** The height of the largest |change|, in metres; every other region in proportion, from zero. */
export const MAX_HEIGHT_M = 120_000

export interface Region3D {
  soato: string
  /** Metres: |change| / the largest |change| × MAX_HEIGHT_M; 0 without a change. */
  height: number
  sign: 'up' | 'down' | 'flat' | 'none'
  /** The latest value with its unit, e.g. "12 419 so‘m/kg". */
  valueText: string
  /** The service's change_pct, signed, e.g. "+0,68%"; null without an earlier period. */
  changeText: string | null
  spoken: string
}

export function regions3D(rows: readonly RegionObservation[]): { regions: Map<string, Region3D>; maxAbs: number; unit: string | null } {
  const published = publishedBasis(rows)
  const changes = rows.map((r) => r.changePct).filter((v): v is number => v !== null && Number.isFinite(v))
  const maxAbs = changes.length ? Math.max(...changes.map(Math.abs)) : 0
  const regions = new Map<string, Region3D>()
  let unit: string | null = null
  for (const row of rows) {
    const shown = displayValue(row, published)
    unit = shown.unit
    const pct = row.changePct !== null && Number.isFinite(row.changePct) ? row.changePct : null
    const sign: Region3D['sign'] = pct === null ? 'none' : pct > 0 ? 'up' : pct < 0 ? 'down' : 'flat'
    const valueText = `${formatPrice(shown.value)} ${shown.unit}`
    const changeText = pct === null ? null : formatPercent(pct, 2)
    regions.set(row.soato, {
      soato: row.soato,
      height: pct === null || maxAbs === 0 ? 0 : (Math.abs(pct) / maxAbs) * MAX_HEIGHT_M,
      sign,
      valueText,
      changeText,
      spoken: `${valueText}${changeText && sign !== 'none' ? `, ${DIRECTION_WORD[sign]}, ${changeText}` : ''}`,
    })
  }
  return { regions, maxAbs, unit }
}
