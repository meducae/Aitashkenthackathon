/** Small presentation helpers shared by the surveillance screens (formatting only; no figure is computed here). */
import type { BadgeTone } from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import type { SurveillanceSignal } from './types'

/** `line:<n>` lineage ids to "12, 13, 15–18". */
export function formatLines(ids: readonly string[]): string {
  const lines = ids
    .map((id) => /^line:(\d+)$/.exec(id)?.[1])
    .filter((v): v is string => v !== undefined)
    .map(Number)
    .sort((a, b) => a - b)
  if (!lines.length) return ids.join(', ')
  const parts: string[] = []
  let start = lines[0]
  let prev = lines[0]
  for (const n of [...lines.slice(1), Number.NaN]) {
    if (n === prev + 1) {
      prev = n
      continue
    }
    parts.push(start === prev ? String(start) : `${start}–${prev}`)
    start = n
    prev = n
  }
  return parts.join(', ')
}


export const PRIORITY: Record<SurveillanceSignal['priority_tier'], { label: string; tone: BadgeTone }> = {
  high: { label: 'Yuqori ustuvorlik', tone: 'critical' },
  medium: { label: 'O‘rta ustuvorlik', tone: 'warning' },
  low: { label: 'Past ustuvorlik', tone: 'info' },
  info: { label: 'Maʼlumot uchun', tone: 'neutral' },
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

const DECIMAL = /^-?\d+(\.\d+)?$/

const formatMeasure = (n: number) => formatNumber(n, Number.isInteger(n) ? 0 : Math.abs(n) < 10 ? 3 : 2)

export function formatValue(value: number | string | null | undefined): string {
  if (value === null || value === undefined) return '–'
  if (typeof value === 'number') return formatMeasure(value)
  // The API sends decimals as strings ("12860000.0000"); they are shown as numbers, like every other figure.
  if (DECIMAL.test(value)) return formatMeasure(Number(value))
  if (ISO_DATE.test(value)) return formatDate(value)
  return value
}

