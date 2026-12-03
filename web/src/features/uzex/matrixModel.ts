/**
 * Pure presentation logic of the surveillance matrix. Nothing here computes a price, a change or an episode: those come
 * from the API (MatrixCell.flags, EpisodeSummary). This module only lays them out: cells aligned to the date axis,
 * episode bands from the API's flags, the tone a flag maps to and the text that names a cell for assistive technology.
 */
import { formatDate, formatDecimalString, formatPercent } from '../../lib/format'
import type { CellFlag, LegendItem, MatrixCell, MatrixRow } from './types'

/** Cells of a row in the order of `dates`; a date the API sent no cell for is undefined (shown as "no data"). */
export function alignCells(row: Pick<MatrixRow, 'cells'>, dates: readonly string[]): (MatrixCell | undefined)[] {
  const byDate = new Map(row.cells.map((c) => [c.date, c]))
  return dates.map((d) => byDate.get(d))
}

const EPISODE_FLAGS: ReadonlySet<CellFlag> = new Set<CellFlag>(['episode', 'episode_start'])

export function hasFlag(cell: MatrixCell | undefined, flag: CellFlag): boolean {
  return cell?.flags?.includes(flag) ?? false
}

function inEpisode(cell: MatrixCell | undefined): boolean {
  return cell?.flags?.some((f) => EPISODE_FLAGS.has(f)) ?? false
}

export type SpanPosition = 'start' | 'mid' | 'end' | 'single'

/**
 * Episode bands for one row, from the API's `episode` / `episode_start` flags. A band runs from an `episode_start`
 * cell (or the window's first episode cell) over the following episode cells. Missing or non-trading cells between
 * two cells of the same episode stay inside the band (the API did not end the episode there); a band never extends
 * past its last flagged cell and never bridges into a new `episode_start`.
 */
export function episodeSpans(cells: readonly (MatrixCell | undefined)[]): (SpanPosition | null)[] {
  const member: boolean[] = cells.map(inEpisode)
  // Bridge gaps (missing / non-trading / absent cells) between two members when the later one continues the episode.
  let lastMember = -1
  for (let i = 0; i < cells.length; i++) {
    if (!member[i]) continue
    const continues = !hasFlag(cells[i], 'episode_start')
    if (lastMember >= 0 && i - lastMember > 1 && continues) {
      const gapIsUnobserved = cells.slice(lastMember + 1, i).every((c) => !c || c.status !== 'observed')
      if (gapIsUnobserved) for (let j = lastMember + 1; j < i; j++) member[j] = true
    }
    lastMember = i
  }
  return member.map((isMember, i) => {
    if (!isMember) return null
    const startsHere = i === 0 || !member[i - 1] || hasFlag(cells[i], 'episode_start')
    const endsHere = i === cells.length - 1 || !member[i + 1] || hasFlag(cells[i + 1], 'episode_start')
    if (startsHere && endsHere) return 'single'
    if (startsHere) return 'start'
    if (endsHere) return 'end'
    return 'mid'
  })
}

export type CellTone = 'critical' | null

/**
 * Red marks a documented monitoring condition: a flag whose legend item the API marks `tone: "flag"`. The client
 * keeps no list of its own, so the colour follows the rules the server documents (and always comes with the
 * critical glyph and the legend's text).
 */
export function cellTone(cell: MatrixCell | undefined, legend: LegendMap): CellTone {
  return cell?.flags?.some((f) => legend.get(f)?.tone === 'flag') ? 'critical' : null
}

/** Flags of a cell that the legend marks as monitoring conditions. */
export function conditionFlags(cell: MatrixCell | undefined, legend: LegendMap): CellFlag[] {
  return orderedFlags(cell).filter((f) => legend.get(f)?.tone === 'flag')
}

export type Direction = 'up' | 'down' | 'flat' | 'small' | null

/** The movement a cell shows, from its flags (below_min_move wins: the change is under the analyst's threshold). */
export function cellDirection(cell: MatrixCell | undefined): Direction {
  if (!cell || cell.status !== 'observed') return null
  if (hasFlag(cell, 'below_min_move')) return 'small'
  if (hasFlag(cell, 'increase')) return 'up'
  if (hasFlag(cell, 'decrease')) return 'down'
  if (hasFlag(cell, 'unchanged')) return 'flat'
  return null
}

export type LegendMap = ReadonlyMap<CellFlag, LegendItem>

export function legendMap(legend: readonly LegendItem[]): LegendMap {
  return new Map(legend.map((item) => [item.flag, item]))
}

export const STATUS_LABEL: Record<MatrixCell['status'], string> = {
  observed: 'Kuzatilgan',
  missing: 'Savdo kuni, kuzatuv yo‘q',
  non_trading: 'Savdo kuni emas',
}

/** Flags in a stable reading order: conditions first, then the movement. */
const FLAG_ORDER: readonly CellFlag[] = [
  'sharp_price_swing',
  'sudden_increase',
  'episode_start',
  'episode',
  'consecutive_increase',
  'increase',
  'decrease',
  'unchanged',
  'below_min_move',
]

export function orderedFlags(cell: MatrixCell | undefined): CellFlag[] {
  const flags = cell?.flags ?? []
  return FLAG_ORDER.filter((f) => flags.includes(f))
}

/** Price with its unit; exact decimals are formatted without float rounding. */
export function formatPrice(value: string | null | undefined, unit?: string): string {
  if (value === null || value === undefined || value === '') return '–'
  const decimals = /\.\d*[1-9]/.test(value) ? 2 : 0
  const text = formatDecimalString(value, decimals)
  return unit ? `${text} ${unit}` : text
}

/** The accessible name of a matrix cell: date, status, values and the meaning of each flag from the API's legend. */
export function describeCell(row: MatrixRow, date: string, cell: MatrixCell | undefined, legend: LegendMap): string {
  const parts = [row.entity_label, formatDate(date)]
  if (!cell) {
    parts.push('maʼlumot yo‘q')
    return parts.join(', ')
  }
  parts.push(STATUS_LABEL[cell.status])
  if (cell.status === 'observed') {
    parts.push(formatPrice(cell.price, row.price_unit_label))
    if (cell.change_pct !== null && cell.change_pct !== undefined) parts.push(`o‘zgarish ${formatPercent(cell.change_pct, 2)}`)
  }
  for (const flag of orderedFlags(cell)) parts.push(legend.get(flag)?.meaning_uz ?? flag)
  return parts.join(', ')
}

export interface SparkSegment {
  d: string
}

/**
 * Sparkline paths from a row's observed prices over trading days. A trading day without an observation breaks the
 * line: nothing is interpolated or carried forward. Non-trading days are skipped, not gaps. Prices are exact decimal strings; Number() is enough for a 24 px drawing.
 */
export function sparkSegments(cells: readonly (MatrixCell | undefined)[], width: number, height: number): SparkSegment[] {
  // Non-trading days are not on a price series (no observation was expected); a missing trading day breaks the line.
  const values = cells
    .filter((c) => c?.status !== 'non_trading')
    .map((c) => (c?.status === 'observed' && c.price != null ? Number(c.price) : null))
  const finite = values.filter((v): v is number => v !== null && Number.isFinite(v))
  if (finite.length < 2) return []
  const low = Math.min(...finite)
  const high = Math.max(...finite)
  const range = high - low || 1
  const step = values.length > 1 ? width / (values.length - 1) : width
  const segments: SparkSegment[] = []
  let current: string[] = []
  // An isolated observation between gaps is drawn as a dot (a zero-length segment with round caps).
  const flush = () => {
    if (current.length === 1) segments.push({ d: `${current[0]} l0,0` })
    else if (current.length > 1) segments.push({ d: current.join(' ') })
    current = []
  }
  values.forEach((v, i) => {
    if (v === null || !Number.isFinite(v)) {
      flush()
      return
    }
    const x = (i * step).toFixed(1)
    const y = (height - 2 - ((v - low) / range) * (height - 4)).toFixed(1)
    current.push(`${current.length ? 'L' : 'M'}${x},${y}`)
  })
  flush()
  return segments
}

/**
 * The width of a trading-day column such that the latest days fill the visible date area exactly, so the grid opens
 * on the latest dates with no column half hidden under the sticky seller column (directive 14 review, 1440 px).
 * Non-trading days keep `offWidth`; trading days get at least `base`. When every day fits, `base` is kept.
 */
export function fitDayWidth(trading: readonly boolean[], base: number, offWidth: number, visible: number): number {
  const total = trading.reduce((sum, t) => sum + (t ? base : offWidth), 0)
  if (visible <= 0 || total <= visible) return base
  let sum = 0
  let tradingDays = 0
  for (let i = trading.length - 1; i >= 0; i--) {
    const w = trading[i] ? base : offWidth
    if (sum + w > visible) break
    sum += w
    if (trading[i]) tradingDays++
  }
  return tradingDays ? base + (visible - sum) / tradingDays : base
}
