/**
 * The command center's regional view: which observed dataset reports a price per region (narx.stat.uz's average
 * market price), which of its products to open on, and the region map's values read from GET /observations/regions.
 * Values, previous values and changes are the service's; this module only looks them up by column name, keys them by
 * SOATO code and formats them.
 */
import type { AnalyticResult, ObservationDatasetOut, ObservationProductKey } from '../../api/generated/contracts'
import { formatDecimalString, formatPercent } from '../../lib/format'
import type { RegionValue } from '../local/RegionMap'
import { productIdOf } from '../local/model'
import { soatoByRegionId } from '../local/regions'
import { OBSERVED_FAMILY } from '../shared/dataClass'

export interface RegionalSource {
  dataset: ObservationDatasetOut
  /** The dataset's price type reported per region. */
  priceType: string
}

/** The first observed dataset with a price type reported per region; null when the snapshot has none. */
export function regionalSource(datasets: readonly ObservationDatasetOut[]): RegionalSource | null {
  for (const dataset of datasets) {
    if (!OBSERVED_FAMILY.has(dataset.data_class)) continue
    const priceType = dataset.price_types.find((p) => p.geography === 'region')
    if (priceType) return { dataset, priceType: priceType.price_type }
  }
  return null
}

/** The product the command center opens on when the URL names none: sugar, the product the AI-11 screening centres on. */
export const DEFAULT_PRODUCT_ID = 'sugar'

/** The product key in the URL when the dataset has it, else the dataset's sugar key, else its first key. */
export function pickProductKey(dataset: Pick<ObservationDatasetOut, 'product_keys'>, wanted: string | null): ObservationProductKey | undefined {
  return (
    dataset.product_keys.find((k) => k.product_key === wanted) ??
    dataset.product_keys.find((k) => productIdOf(k.product_key) === DEFAULT_PRODUCT_ID) ??
    dataset.product_keys[0]
  )
}

export interface RegionView {
  /** Keyed by SOATO code; regions without a value are absent (the map hatches them). */
  values: Map<string, RegionValue>
  period: string | null
  previousPeriod: string | null
  /** The value column's name and unit as the service states them. */
  valueLabel: string
  unit: string
}

function fact(result: AnalyticResult, name: string): string | null {
  const value = result.facts?.find((f) => f.name === name)?.value
  return typeof value === 'string' ? value : null
}

/** The region map's input from a GET /observations/regions result. */
export function regionView(result: AnalyticResult): RegionView {
  const table = result.tables?.find((t) => t.name === 'regions') ?? result.tables?.[0]
  const columns = table?.columns ?? []
  const at = (name: string) => columns.findIndex((c) => c.name === name)
  const [region, value, changePct, observations] = [at('region_id'), at('value'), at('change_pct'), at('observations')]
  const values = new Map<string, RegionValue>()
  if (table && region >= 0 && value >= 0) {
    for (const row of table.rows) {
      const id = row[region]
      const soato = soatoByRegionId(typeof id === 'string' ? id : null)
      const raw = row[value]
      if (!soato || raw === null || raw === undefined || raw === '') continue
      const entry: RegionValue = { value: Number(raw), text: formatDecimalString(String(raw), 0) }
      const change = changePct >= 0 ? row[changePct] : null
      if (change !== null && change !== undefined && change !== '') {
        const n = Number(change)
        entry.changeText = formatPercent(n, 2)
        entry.direction = n > 0 ? 'up' : n < 0 ? 'down' : 'flat'
      }
      const count = observations >= 0 ? row[observations] : null
      if (typeof count === 'number') entry.note = `${count} ta kuzatuv`
      values.set(soato, entry)
    }
  }
  const valueColumn = value >= 0 ? columns[value] : undefined
  return {
    values,
    period: fact(result, 'period'),
    previousPeriod: fact(result, 'previous_period'),
    valueLabel: valueColumn?.label_uz ?? 'Narx',
    unit: valueColumn?.unit ?? '',
  }
}
