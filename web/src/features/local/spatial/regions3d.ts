/**
 * The 3D map's values (pure, decision 65). Every region stands on the same base slab, the country's relief, which is
 * not data. The data extrusion sits on top of it: |weekly change| on a fixed scale, linear from zero and never negative.
 * The colour is a graded diverging class of the signed change on the same scale (scales.ts): zero is neutral, then
 * CHANGE_STEPS steps a side, so the size of a change reads and a small fall is pale, not an alarm.
 *
 * The scale's bound is the series' largest weekly |change| as the service states it (`series_change_pct_abs_max`), so
 * heights and colours keep their meaning from week to week. Without that fact it is the shown week's largest |change|,
 * and the legend says so. A region without a row has no data extrusion and no class («kuzatuv yo‘q»).
 */
import { formatPercent } from '../../../lib/format'
import { DIRECTION_WORD, formatChange, formatPrice } from '../format'
import { displayChange, displayValue, publishedBasis, type RegionObservation } from '../model'
import { changeStep } from './scales'

/** The base slab under every region, in metres: the same for all, never data. */
export const SLAB_M = 16_000
/** The data extrusion at the scale's bound, in metres; a smaller |change| in proportion, from zero. */
export const MAX_DATA_HEIGHT_M = 160_000

export interface Region3D {
  soato: string
  /** Metres above the slab: min(1, |change| / bound) × MAX_DATA_HEIGHT_M; 0 without a change. */
  height: number
  /** −CHANGE_STEPS … CHANGE_STEPS (scales.ts), 0 for no change; null without an earlier period. */
  step: number | null
  sign: 'up' | 'down' | 'flat' | 'none'
  /** The service's change_pct; null without an earlier period. */
  pct: number | null
  /** The latest value with its unit, e.g. "12 419 so‘m/kg". */
  valueText: string
  /** The service's change_pct, signed, e.g. "+0,68%"; null without an earlier period. */
  changeText: string | null
  /** The change in money on the value's basis, e.g. "+83 so‘m/kg"; null without one. */
  amountText: string | null
  spoken: string
}

export interface Regions3D {
  regions: Map<string, Region3D>
  /** The scale's bound (%), or null when no region has a change. */
  bound: number | null
  /** Where the bound comes from: the service's series fact, or the shown week. */
  boundSource: 'series' | 'week' | null
  unit: string | null
}

export function regions3D(rows: readonly RegionObservation[], seriesBound: number | null = null): Regions3D {
  const published = publishedBasis(rows)
  const changes = rows.map((r) => r.changePct).filter((v): v is number => v !== null && Number.isFinite(v))
  const weekMax = changes.length ? Math.max(...changes.map(Math.abs)) : 0
  const useSeries = seriesBound !== null && Number.isFinite(seriesBound) && seriesBound > 0
  const bound = useSeries ? seriesBound : weekMax > 0 ? weekMax : null
  const regions = new Map<string, Region3D>()
  let unit: string | null = null
  for (const row of rows) {
    const shown = displayValue(row, published)
    unit = shown.unit
    const pct = row.changePct !== null && Number.isFinite(row.changePct) ? row.changePct : null
    const sign: Region3D['sign'] = pct === null ? 'none' : pct > 0 ? 'up' : pct < 0 ? 'down' : 'flat'
    const valueText = `${formatPrice(shown.value)} ${shown.unit}`
    const changeText = pct === null ? null : formatPercent(pct, 2)
    const amount = pct === null ? null : displayChange(row, published)
    const amountText = amount ? `${formatChange(amount.value)} ${amount.unit}` : null
    regions.set(row.soato, {
      soato: row.soato,
      height: pct === null || bound === null ? 0 : Math.min(1, Math.abs(pct) / bound) * MAX_DATA_HEIGHT_M,
      step: pct === null ? null : bound === null ? 0 : changeStep(pct, bound),
      sign,
      pct,
      valueText,
      changeText,
      amountText,
      spoken: `${valueText}${changeText && sign !== 'none' ? `, ${DIRECTION_WORD[sign]}, ${changeText}` : ''}`,
    })
  }
  return { regions, bound, boundSource: bound === null ? null : useSeries ? 'series' : 'week', unit }
}
