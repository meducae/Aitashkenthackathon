/**
 * PriceChart's data contract and its pure rules (directive 11 §10, decision 63). Features hand PriceChart recorded
 * observations from the backend and never import the chart library; nothing here computes a price or a change.
 *
 * - Times are ISO dates of observations. Points are sorted and a repeated date keeps its last value (the library
 *   requires strictly ascending times); `value: null` is a recorded gap and is drawn as a gap, never bridged.
 * - The reported minimum and maximum are a band (`range`), never candles: there is no authentic OHLC here.
 * - An interval (1W..ALL) is offered only when at least two observations fall inside it.
 */
import type { ChartKind, Range } from '../../workspace/terminal/state'

export interface PricePoint {
  /** ISO date of the observation (YYYY-MM-DD). */
  time: string
  /** null: a recorded gap (a period without a comparable figure). */
  value: number | null
}

export interface PriceRangePoint {
  time: string
  min: number
  max: number
}

export type SeriesRole = 'primary' | 'comparison' | 'benchmark' | 'expected' | 'scenario'

export interface PriceSeries {
  id: string
  /** Legend and tooltip name, with its geography or market where it differs ("Toshkent shahri", "Astana"). */
  label: string
  points: readonly PricePoint[]
  role?: SeriesRole
  /** Draw as steps (monthly or weekly figures that hold until the next one). */
  step?: boolean
}

export interface PriceEpisode {
  id: string
  from: string
  to: string
  label: string
}

export type PriceMarkerKind = 'event' | 'signal' | 'episode' | 'data_quality' | 'shock'

export interface PriceMarker {
  id: string
  time: string
  kind: PriceMarkerKind
  label: string
}

export const MARKER_NAMES: Record<PriceMarkerKind, string> = {
  event: 'Hodisa',
  signal: 'Signal',
  episode: 'Epizod',
  data_quality: 'Ma’lumot sifati',
  shock: 'Iqtisodiy omil',
}

export interface PriceBand {
  id: string
  label: string
  low: number
  high: number
  /** Time-bounded band; omitted, it spans the chart. */
  from?: string
  to?: string
}

export interface PriceLevel {
  id: string
  label: string
  value: number
}

export interface PriceDisclosure {
  /** Where the figures come from ("uzex.uz kotirovkalari"). */
  source: string
  /** "kunlik (savdo kunlari)", "haftalik", "oylik". */
  frequency: string
  /** Data class wording as the API gives it, when the view mixes nothing else. */
  dataClass?: string
}

export const RANGE_DAYS: Record<Exclude<Range, 'ALL'>, number> = { '1W': 7, '1M': 31, '3M': 92, '6M': 183, '1Y': 366 }
export const RANGE_LABELS: Record<Range, string> = { '1W': '1H', '1M': '1O', '3M': '3O', '6M': '6O', '1Y': '1Y', ALL: 'Hammasi' }
export const RANGE_NAMES: Record<Range, string> = {
  '1W': '1 hafta',
  '1M': '1 oy',
  '3M': '3 oy',
  '6M': '6 oy',
  '1Y': '1 yil',
  ALL: 'Butun davr',
}

const ISO = /^\d{4}-\d{2}-\d{2}$/

export function dayNumber(iso: string): number {
  return Date.UTC(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)) - 1, Number(iso.slice(8, 10))) / 86_400_000
}

export function isoFromDay(day: number): string {
  return new Date(day * 86_400_000).toISOString().slice(0, 10)
}

/** Sorted by date, one point per date (the last given wins), invalid dates and non-finite values dropped. */
export function cleanPoints(points: readonly PricePoint[]): PricePoint[] {
  const byDate = new Map<string, PricePoint>()
  for (const p of points) {
    if (!ISO.test(p.time)) continue
    if (p.value !== null && !Number.isFinite(p.value)) continue
    byDate.set(p.time, p)
  }
  return [...byDate.values()].sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0))
}

export function cleanRange(points: readonly PriceRangePoint[]): PriceRangePoint[] {
  const byDate = new Map<string, PriceRangePoint>()
  for (const p of points) {
    if (!ISO.test(p.time) || !Number.isFinite(p.min) || !Number.isFinite(p.max) || p.min > p.max) continue
    byDate.set(p.time, p)
  }
  return [...byDate.values()].sort((a, b) => (a.time < b.time ? -1 : 1))
}

/** The dates with an observed value across all series, sorted. */
function observedDates(series: readonly PriceSeries[]): string[] {
  const dates = new Set<string>()
  for (const s of series) for (const p of s.points) if (p.value !== null && ISO.test(p.time)) dates.add(p.time)
  return [...dates].sort()
}

/** Intervals with at least two observations inside them (counted back from the latest observation); ALL when any. */
export function availableRanges(series: readonly PriceSeries[]): Range[] {
  const dates = observedDates(series)
  if (dates.length === 0) return []
  const last = dayNumber(dates.at(-1)!)
  const out: Range[] = []
  for (const r of Object.keys(RANGE_DAYS) as Exclude<Range, 'ALL'>[]) {
    const inside = dates.filter((d) => dayNumber(d) >= last - RANGE_DAYS[r]).length
    // Offer an interval only if it shows less than the whole series and has two observations to compare.
    if (inside >= 2 && inside < dates.length) out.push(r)
  }
  out.push('ALL')
  return out
}

/**
 * The visible period: an explicit from/to wins (clamped to the data), else the interval back from the latest
 * observation, else everything. Returns null when nothing is observed.
 */
export function visiblePeriod(
  series: readonly PriceSeries[],
  range: Range | null,
  from: string | null = null,
  to: string | null = null,
): { from: string; to: string } | null {
  const dates = observedDates(series)
  if (dates.length === 0) return null
  const first = dates[0]
  const last = dates.at(-1)!
  if (from || to) {
    const f = from && from > first ? from : first
    const t = to && to < last ? to : last
    return f <= t ? { from: f, to: t } : { from: first, to: last }
  }
  if (range && range !== 'ALL' && availableRanges(series).includes(range)) {
    const start = isoFromDay(dayNumber(last) - RANGE_DAYS[range])
    return { from: start > first ? start : first, to: last }
  }
  return { from: first, to: last }
}

/** The chart kinds a set of series supports: `range` needs a reported min-max band. */
export function availableKinds(hasRange: boolean): ChartKind[] {
  return hasRange ? ['line', 'area', 'baseline', 'step', 'range'] : ['line', 'area', 'baseline', 'step']
}

export const KIND_LABELS: Record<ChartKind, string> = {
  line: 'Chiziq',
  area: 'Maydon',
  baseline: 'Bazaviy',
  step: 'Pog‘ona',
  range: 'Min–maks',
}

/** All dates on the chart's time scale: every series point (gaps included) and every band point, sorted. */
export function scaleDates(series: readonly PriceSeries[], range: readonly PriceRangePoint[] = []): string[] {
  const dates = new Set<string>()
  for (const s of series) for (const p of s.points) if (ISO.test(p.time)) dates.add(p.time)
  for (const p of range) if (ISO.test(p.time)) dates.add(p.time)
  return [...dates].sort()
}

/** The first date on the scale at or after `from` and the last at or before `to`; null when none lies between. */
export function snapSpan(dates: readonly string[], from: string, to: string): { from: string; to: string } | null {
  const a = dates.find((d) => d >= from)
  const b = dates.findLast((d) => d <= to)
  return a && b && a <= b ? { from: a, to: b } : null
}

/** The scale date nearest to `time` (ties go earlier); null on an empty scale. */
export function snapDate(dates: readonly string[], time: string): string | null {
  if (dates.length === 0) return null
  const t = dayNumber(time)
  let best = dates[0]
  for (const d of dates) if (Math.abs(dayNumber(d) - t) < Math.abs(dayNumber(best) - t)) best = d
  return best
}

/** The observed value of a series on a date, if any. */
export function valueOn(series: PriceSeries | undefined, date: string): number | null {
  return series?.points.find((p) => p.time === date)?.value ?? null
}
