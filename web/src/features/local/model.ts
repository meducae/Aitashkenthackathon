/**
 * Observations as the workspace reads them. District rows come from `GET /geographic-markets/observations` (session
 * dna, kind local_markets.district_observations): one row per district and period with the district's previous observed
 * period, the exact changes computed by the service and the row's lineage (source file and line). Region rows come from
 * `GET /observations/regions` (session data): one period of the stat agency's region rows. The client computes no
 * figure of its own: values and changes are the service's, only rounded for display.
 */
import type { AnalyticResult, ResultTable } from '../../api/generated/contracts'
import { decimalSign, isDecimal, normalizeDecimal, numberToDecimal } from './decimal'
import { districtForRow, type DistrictKey } from './districtIndex'
import { soatoByRegionId } from './regions'

export const OBSERVATIONS_TABLE = 'observations'

export interface DistrictObservation {
  marketId: string
  regionId: string | null
  /** The source's own district name ("Yashnobod tumani"); the map label comes from the key table. */
  district: string
  soato: string | null
  /** First day of the series period (the ISO week's Monday for weekly sources). */
  period: string
  /** The day the source itself published (a Wednesday for narx.stat.uz). */
  sourceDate: string | null
  /** Exact decimal in `unit` (the observation layer's normalised unit). */
  value: string
  unit: string | null
  /** The source's own text ("12916.666666666666") and its unit label as published ("so‘m/kg"); shown verbatim. */
  publishedValue: string | null
  publishedUnit: string | null
  previousPeriod: string | null
  previousSourceDate: string | null
  previousValue: string | null
  previousPublishedValue: string | null
  /** The service's exact change in `unit` (value − previous value). */
  change: string | null
  /**
   * The service's exact change of the two published texts, in `publishedUnit` (recomputed from the source rows; null
   * when either text is not a plain number or the two units differ).
   */
  publishedChange: string | null
  changePct: number | null
  missingPeriods: number | null
  observationId: string | null
  previousObservationId: string | null
  sourceColumn: string | null
  sourceSheet: string | null
  sourceUrl: string | null
  sourceFileId: string | null
  sourceLine: number | null
}

type Cell = unknown

function asText(v: Cell): string | null {
  if (v === null || v === undefined || v === '') return null
  return String(v)
}

function asDecimal(v: Cell): string | null {
  if (typeof v === 'number') return numberToDecimal(v)
  if (typeof v === 'string' && isDecimal(v)) return normalizeDecimal(v)
  return null
}

function asNumber(v: Cell): number | null {
  const n = typeof v === 'number' ? v : typeof v === 'string' && v !== '' ? Number(v) : NaN
  return Number.isFinite(n) ? n : null
}

function asInt(v: Cell): number | null {
  const n = typeof v === 'number' ? v : typeof v === 'string' && v !== '' ? Number(v) : NaN
  return Number.isInteger(n) ? n : null
}

function reader(table: ResultTable) {
  const index = new Map(table.columns.map((c, i) => [c.name, i]))
  return {
    has: (name: string) => index.has(name),
    unit: (name: string) => table.columns[index.get(name) ?? -1]?.unit ?? null,
    get: (row: Cell[], name: string): Cell => {
      const i = index.get(name)
      return i === undefined ? null : row[i]
    },
  }
}

/** Rows of the observations endpoint, in the server's order. Rows without a period or value are dropped. */
export function parseObservations(result: AnalyticResult | undefined): DistrictObservation[] {
  const table = result?.tables?.find((t) => t.name === OBSERVATIONS_TABLE)
  if (!table) return []
  const r = reader(table)
  const valueUnit = r.unit('value')
  const out: DistrictObservation[] = []
  for (const row of table.rows) {
    const period = asText(r.get(row, 'period'))
    const value = asDecimal(r.get(row, 'value'))
    const marketId = asText(r.get(row, 'market_id'))
    if (!period || !value || !marketId) continue
    out.push({
      marketId,
      regionId: asText(r.get(row, 'region_id')),
      district: asText(r.get(row, 'district')) ?? marketId,
      soato: asText(r.get(row, 'soato')),
      period,
      sourceDate: asText(r.get(row, 'source_date')),
      value,
      unit: valueUnit,
      publishedValue: asText(r.get(row, 'published_value')),
      publishedUnit: asText(r.get(row, 'published_unit')),
      previousPeriod: asText(r.get(row, 'previous_period')),
      previousSourceDate: asText(r.get(row, 'previous_source_date')),
      previousValue: asDecimal(r.get(row, 'previous_value')),
      previousPublishedValue: asText(r.get(row, 'previous_published_value')),
      change: asDecimal(r.get(row, 'change')),
      publishedChange: asDecimal(r.get(row, 'published_change')),
      changePct: asNumber(r.get(row, 'change_pct')),
      missingPeriods: asInt(r.get(row, 'missing_periods')),
      observationId: asText(r.get(row, 'observation_id')),
      previousObservationId: asText(r.get(row, 'previous_observation_id')),
      sourceColumn: asText(r.get(row, 'source_column')),
      sourceSheet: asText(r.get(row, 'source_sheet')),
      sourceUrl: asText(r.get(row, 'source_url')),
      sourceFileId: asText(r.get(row, 'source_file_id')),
      sourceLine: asInt(r.get(row, 'source_line')),
    })
  }
  return out
}

/** One observed week of a regional series as the regions endpoint lists it (its `periods` table), oldest first. */
export interface RegionPeriod {
  period: string
  /** The day the source published it, when the service gives it. */
  sourceDay: string | null
  /** How many regions have a value that week. */
  unitsWithData: number | null
}

/** The observed weeks of the regions endpoint's `periods` table, oldest first; none without it. */
export function regionPeriods(result: AnalyticResult | undefined): RegionPeriod[] {
  const table = result?.tables?.find((t) => t.name === 'periods')
  if (!table) return []
  const r = reader(table)
  return table.rows
    .map((row) => ({ period: asText(r.get(row, 'period')) ?? '', sourceDay: asText(r.get(row, 'source_day')), unitsWithData: asInt(r.get(row, 'units_with_data')) }))
    .filter((p) => p.period)
    .sort((a, b) => (a.period < b.period ? -1 : a.period > b.period ? 1 : 0))
}

/** A series' value per period (the service's exact text) with the unit its table states. */
export function seriesValues(result: AnalyticResult | undefined): Map<string, { value: string; unit: string | null }> {
  const table = result?.tables?.find((t) => t.name === 'series') ?? result?.tables?.[0]
  const out = new Map<string, { value: string; unit: string | null }>()
  if (!table) return out
  const r = reader(table)
  const unit = r.unit('value')
  for (const row of table.rows) {
    const period = asText(r.get(row, 'period'))
    const value = asDecimal(r.get(row, 'value'))
    if (period && value) out.set(period, { value, unit })
  }
  return out
}

/**
 * The series' largest weekly |change| in per cent, as the service states it (fact `series_change_pct_abs_max`, every
 * period at the asked level), or null without it: the fixed bound of every change scale (decision 65).
 */
export function seriesChangeBound(result: AnalyticResult | undefined): number | null {
  const value = result?.facts?.find((f) => f.name === 'series_change_pct_abs_max')?.value
  const n = typeof value === 'number' ? value : typeof value === 'string' ? Number(value) : Number.NaN
  return Number.isFinite(n) && n > 0 ? n : null
}

/** Observed periods, oldest first. */
export function periodsOf(rows: readonly DistrictObservation[]): string[] {
  return [...new Set(rows.map((r) => r.period))].sort()
}

export interface KeyedObservation {
  key: DistrictKey
  row: DistrictObservation
}

/** The observation of each district of one region in one period, by SOATO code (rows that do not join are left out). */
export function observationsAt(rows: readonly DistrictObservation[], period: string | null, region: string): Map<string, KeyedObservation> {
  const out = new Map<string, KeyedObservation>()
  if (!period) return out
  for (const row of rows) {
    if (row.period !== period) continue
    const key = districtForRow(row, region)
    if (key) out.set(key.soato, { key, row })
  }
  return out
}

/** Rows that do not join a district of the region (another region, or a name without a code): listed, never mapped. */
export function unmatchedRows(rows: readonly DistrictObservation[], region: string): DistrictObservation[] {
  return rows.filter((r) => districtForRow(r, region) === null)
}

/**
 * The newest period's day: the source's own when every row of the period agrees on one; otherwise none (a period's
 * first day is not an observation day, so it is never shown as one).
 */
export function latestDay(rows: readonly { period: string; day: string | null }[]): string | null {
  const latest = rows.reduce<string | null>((max, r) => (max === null || r.period > max ? r.period : max), null)
  if (latest === null) return null
  const days = new Set(rows.filter((r) => r.period === latest).map((r) => r.day))
  const [only] = days
  return days.size === 1 && only ? only : null
}

/** One district's observed periods, oldest first. */
export function seriesOf(rows: readonly DistrictObservation[], soato: string | null, region: string): DistrictObservation[] {
  if (!soato) return []
  return rows.filter((r) => districtForRow(r, region)?.soato === soato).sort((a, b) => a.period.localeCompare(b.period))
}

/** published: the service's change of the two published texts; snapshot: its change in the snapshot unit. */
export type ChangeBasis = 'published' | 'snapshot'

export interface DisplayChange {
  /** Exact decimal. */
  value: string
  unit: string
  basis: ChangeBasis
  direction: 'up' | 'down' | 'flat'
}

/** What the display rules read of a row: district rows and region rows alike. */
export type PriceRow = Pick<DistrictObservation, 'value' | 'unit' | 'publishedValue' | 'publishedUnit' | 'change' | 'publishedChange'>

/** The published unit label as the service gives it ("so‘m/kg"), else the snapshot unit; never an invented unit. */
export function priceUnit(row: Pick<DistrictObservation, 'publishedUnit' | 'unit'>, published: boolean): string {
  if (published && row.publishedUnit) return row.publishedUnit
  return row.unit ?? 'birlik ko‘rsatilmagan'
}

/** The row's published text, when it has one with a unit label and it is a plain number. */
function publishedText(row: PriceRow): string | null {
  return row.publishedValue && row.publishedUnit && isDecimal(row.publishedValue) ? row.publishedValue : null
}

/**
 * Whether a set of rows compared together (one period on the map, one district's series) can all be shown in their
 * published unit: every row has a published text and the same published unit label. Otherwise all of them use the
 * snapshot value, so published and snapshot values never share one scale or one unit label.
 */
export function publishedBasis(rows: readonly PriceRow[]): boolean {
  const units = new Set(rows.map((r) => r.publishedUnit))
  return rows.length > 0 && rows.every((r) => publishedText(r) !== null) && units.size === 1
}

/**
 * The price shown for a row: the source's own text with its published unit when the service gives both (and the set
 * it is compared within allows it, `published`), else the snapshot value.
 */
export function displayValue(row: PriceRow, published = true): { value: string; unit: string; published: boolean } {
  const text = published ? publishedText(row) : null
  if (text !== null) return { value: normalizeDecimal(text) ?? text, unit: priceUnit(row, true), published: true }
  return { value: row.value, unit: priceUnit(row, false), published: false }
}

/**
 * The change from the district's previous observed period, as the service computed it: the change of the two published
 * texts in the published unit when it is given, else the change in the snapshot unit. Null for a district's first
 * observed period (and when the service gives neither).
 */
export function displayChange(row: PriceRow, published = true): DisplayChange | null {
  // The change is on the value's basis: beside a published value only the published change (none without one), never
  // the snapshot change in the snapshot unit.
  const onPublished = published && row.publishedUnit !== null
  const value = onPublished ? row.publishedChange : row.change
  if (value === null) return null
  const sign = decimalSign(value)
  const basis: ChangeBasis = onPublished ? 'published' : 'snapshot'
  return { value, unit: priceUnit(row, onPublished), basis, direction: sign > 0 ? 'up' : sign < 0 ? 'down' : 'flat' }
}

export const REGIONS_TABLE = 'regions'

/** One region row of `GET /observations/regions` for its period (a region without a value is left out). */
export interface RegionObservation extends PriceRow {
  /** 4-digit SOATO code, from the server's region id. */
  soato: string
  regionId: string
  changePct: number | null
  /** The source's own day of the row and of the compared row (narx.stat.uz: the file's Wednesday), when given. */
  sourceDay: string | null
  previousSourceDay: string | null
}

export interface RegionObservations {
  rows: RegionObservation[]
  /** First day of the period shown, and of the one compared with (the newest earlier period with data). */
  period: string | null
  previousPeriod: string | null
  /** The service's region ids that are not one of the 14 regions (counted, never drawn). */
  unknownRegions: number
}

/**
 * The region rows of the regions endpoint. Published text, unit and day are read when the service gives them (optional
 * columns, by name); without them the rows use the snapshot value, under the same one-basis rule as district rows.
 */
export function parseRegionRows(result: AnalyticResult | undefined): RegionObservations {
  const table = result?.tables?.find((t) => t.name === REGIONS_TABLE)
  const params = (result?.params ?? {}) as Record<string, unknown>
  const out: RegionObservations = { rows: [], period: asText(params.period), previousPeriod: asText(params.previous_period), unknownRegions: 0 }
  if (!table) return out
  const r = reader(table)
  const unit = r.unit('value')
  for (const row of table.rows) {
    const regionId = asText(r.get(row, 'region_id'))
    const value = asDecimal(r.get(row, 'value'))
    if (!regionId || !value) continue
    const soato = soatoByRegionId(regionId)
    if (!soato) {
      out.unknownRegions += 1
      continue
    }
    out.rows.push({
      soato,
      regionId,
      value,
      unit,
      publishedValue: asText(r.get(row, 'published_value')),
      publishedUnit: asText(r.get(row, 'published_unit')),
      change: asDecimal(r.get(row, 'change')),
      publishedChange: asDecimal(r.get(row, 'published_change')),
      changePct: asNumber(r.get(row, 'change_pct')),
      sourceDay: asText(r.get(row, 'source_day')),
      previousSourceDay: asText(r.get(row, 'previous_source_day')),
    })
  }
  return out
}

/**
 * The region's own row as the benchmark of its districts in one period, on their basis: its published text when the
 * districts are shown in their published unit and the region row has one in the same unit; its snapshot value when both
 * are in the same snapshot unit. Otherwise null: one comparison never mixes two bases.
 */
export function benchmarkOf(
  region: RegionObservation | null | undefined,
  districts: readonly PriceRow[],
  published: boolean,
): { value: { value: string; unit: string }; change: DisplayChange | null } | null {
  if (!region || districts.length === 0) return null
  if (published) {
    if (!publishedBasis([...districts, region]) || region.publishedUnit !== districts[0].publishedUnit) return null
  } else if (region.unit === null || districts.some((d) => d.unit !== region.unit)) {
    return null
  }
  return { value: displayValue(region, published), change: displayChange(region, published) }
}

export const LEVEL_CLASSES = 5

/**
 * Price-level class (0 … LEVEL_CLASSES − 1) of each observed district in one period: equal steps between the period's
 * observed minimum and maximum. One value (or all equal) sits in the middle class. Values compare within one unit only.
 */
export function levelClasses(values: ReadonlyMap<string, number>): { classes: Map<string, number>; min: number | null; max: number | null } {
  const nums = [...values.values()].filter(Number.isFinite)
  const classes = new Map<string, number>()
  if (nums.length === 0) return { classes, min: null, max: null }
  const min = Math.min(...nums)
  const max = Math.max(...nums)
  for (const [k, v] of values) {
    if (!Number.isFinite(v)) continue
    classes.set(k, max === min ? Math.floor(LEVEL_CLASSES / 2) : Math.min(LEVEL_CLASSES - 1, Math.floor(((v - min) / (max - min)) * LEVEL_CLASSES)))
  }
  return { classes, min, max }
}

/** Whole weeks between two ISO dates (for weekly periods). */
export function weeksBetween(from: string, to: string): number {
  const ms = Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)
  return Math.round(ms / (7 * 86_400_000))
}

/** "sugar~72c5b40d" → "sugar": product keys are "<product_id>~<8 hex>" (warehouse contract). */
export function productIdOf(productKey: string | null): string | null {
  const m = productKey?.match(/^([a-z0-9_]+)~[0-9a-f]{8}$/)
  return m ? m[1] : null
}

/** Most date labels on the series chart's axis; every observed week keeps a tick. */
export const AXIS_DATE_LABELS = 4

/**
 * The points whose dates are labelled on the series chart: the selected one (or the latest), then every k-th point
 * counted outward from it, k growing with the number of points, so labels never crowd the axis.
 */
export function labelledIndices(count: number, selected: number, most = AXIS_DATE_LABELS): number[] {
  if (count <= 0) return []
  const anchor = selected >= 0 && selected < count ? selected : count - 1
  const step = Math.max(1, Math.ceil(count / most))
  return Array.from({ length: count }, (_, i) => i).filter((i) => Math.abs(i - anchor) % step === 0)
}
