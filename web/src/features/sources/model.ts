/**
 * Presentation of /manbalar values: labels, tones and short summaries of what the API returns. Pure functions; no
 * figure is computed here beyond counting what a response already lists.
 */
import type { BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import { formatDate, formatNumber } from '../../lib/format'
import type { RunFilters, SourceOut } from './api'

export interface Look {
  label: string
  tone: BadgeTone
  icon: IconName
}

const UNKNOWN: Look = { label: 'Noma’lum', tone: 'neutral', icon: 'question' }

export const INTEGRATION: Record<string, Look> = {
  connected: { label: 'Ulangan', tone: 'success', icon: 'check-circle' },
  manual_upload: { label: 'Saqlangan fayllar', tone: 'info', icon: 'document' },
  awaiting_authorization: { label: 'Ruxsat kutilmoqda', tone: 'warning', icon: 'lock' },
  disabled: { label: 'O‘chirilgan', tone: 'neutral', icon: 'prohibit' },
  error: { label: 'Xato', tone: 'critical', icon: 'critical' },
}

export const FRESHNESS: Record<string, Look> = {
  fresh: { label: 'Yangi', tone: 'success', icon: 'check-circle' },
  stale: { label: 'Eskirgan', tone: 'warning', icon: 'hourglass' },
  static: { label: 'Statik', tone: 'neutral', icon: 'document' },
  never: { label: 'Ma’lumot yo‘q', tone: 'neutral', icon: 'minus' },
}

export const RUN_STATUS: Record<string, Look> = {
  queued: { label: 'Navbatda', tone: 'neutral', icon: 'hourglass' },
  running: { label: 'Bajarilmoqda', tone: 'info', icon: 'pulse' },
  succeeded: { label: 'Muvaffaqiyatli', tone: 'success', icon: 'check-circle' },
  partially_succeeded: { label: 'Qisman', tone: 'warning', icon: 'warning' },
  failed: { label: 'Muvaffaqiyatsiz', tone: 'critical', icon: 'critical' },
  cancelled: { label: 'Bekor qilingan', tone: 'neutral', icon: 'close-circle' },
}

export const FILE_STATUS: Record<string, Look> = {
  received: { label: 'Qabul qilindi', tone: 'neutral', icon: 'inbox' },
  ingested: { label: 'Yuklandi', tone: 'success', icon: 'check-circle' },
  rejected: { label: 'Rad etildi', tone: 'critical', icon: 'close-circle' },
}

export const RULE_CLASS: Record<string, string> = {
  A: 'A · tasdiqlangan xato',
  B: 'B · shubhali',
  C: 'C · qonuniy, noodatiy',
  D: 'D · to‘liqsiz',
  E: 'E · tekshirilmagan',
}

export const RELIABILITY: Record<string, string> = {
  accepted: 'Qabul qilingan',
  accepted_with_limitations: 'Cheklov bilan qabul',
  quarantined: 'Karantinda',
  rejected: 'Rad etilgan',
}

export const DECISIONS: Record<string, string> = {
  accept: 'Qabul',
  accept_with_limitations: 'Cheklov bilan qabul',
  reject: 'Rad',
  keep_quarantined: 'Karantinda qoldirish',
}

export const CALENDAR_BASIS: Record<string, string> = {
  official_schedule: 'Rasmiy savdo jadvali',
  weekday_rule: 'Dushanba–juma qoidasi (bayramlar belgilanmagan)',
  observed_activity: 'Kuzatilgan faollik (to‘liq bitimlar)',
}

export const IDENTIFIABILITY: Record<string, Look> = {
  directly_observed: { label: 'Bevosita kuzatilgan', tone: 'success', icon: 'eye' },
  estimated_from_data: { label: 'Ma’lumotdan baholangan', tone: 'info', icon: 'chart' },
  borrowed_from_research: { label: 'Tadqiqotdan olingan', tone: 'neutral', icon: 'book' },
  scenario_assumption: { label: 'Ssenariy farazi', tone: 'warning', icon: 'flask' },
  unidentified: { label: 'Aniqlanmagan', tone: 'neutral', icon: 'question' },
}

export const RUN_MODE: Record<string, string> = {
  full: 'To‘liq',
  incremental: 'Qo‘shimcha',
  backfill: 'Orqaga to‘ldirish',
  reprocess: 'Qayta ishlash',
}

export const VERSION_STATUS: Record<string, string> = {
  current: 'Amaldagi',
  superseded: 'Eskirgan tahrir',
}

export const PARAMETER_SET_STATUS: Record<string, string> = {
  defaults: 'Boshlang‘ich qiymatlar (kalibrlanmagan)',
  draft: 'Qoralama',
  active: 'Faol',
  retired: 'Arxivda',
}

const CADENCE: Record<string, string> = { P1D: 'kunlik', P7D: 'haftalik', P1M: 'oylik', static: 'statik' }

export const look = (table: Record<string, Look>, key: string | null | undefined): Look =>
  (key ? table[key] : undefined) ?? { ...UNKNOWN, label: key ?? UNKNOWN.label }

export const labelOf = (table: Record<string, string>, key: string | null | undefined): string =>
  (key ? table[key] : undefined) ?? key ?? '—'

export function cadenceLabel(cadence: string | null | undefined): string {
  return cadence ? (CADENCE[cadence] ?? cadence) : '—'
}

/** The freshness line under a source: the newest observation in the current snapshot and its age. */
export function freshnessText(f: { data_coverage_end?: string | null; age_days?: number | null; expected_cadence?: string | null }): string {
  if (!f.data_coverage_end) return `Kutilgan davriylik: ${cadenceLabel(f.expected_cadence)}`
  const age = f.age_days === null || f.age_days === undefined ? '' : ` · ${formatNumber(f.age_days)} kun oldin`
  return `${formatDate(f.data_coverage_end)} gacha${age} · ${cadenceLabel(f.expected_cadence)}`
}

export function shortSha(sha: string | null | undefined, length = 12): string {
  return sha ? sha.slice(0, length) : '—'
}

const num = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null)

/**
 * One line for a run's stats. Live refreshes report requests and files; file ingestions report rows; a re-upload of
 * stored bytes is a recorded no-op.
 */
export function runSummary(stats: Record<string, unknown> | null | undefined): string {
  if (!stats) return '—'
  const availability = stats.availability as Record<string, unknown> | undefined
  if (availability) {
    const parts = [`${formatNumber(num(availability.requests) ?? 0)} so‘rov`]
    const failed = (num(availability.failed) ?? 0) + (num(availability.robots_disallowed) ?? 0)
    if (failed) parts.push(`${formatNumber(failed)} muvaffaqiyatsiz`)
    parts.push(`${formatNumber(num(stats.new_files) ?? 0)} yangi fayl`)
    if (num(stats.duplicates)) parts.push(`${formatNumber(num(stats.duplicates))} takror`)
    return parts.join(' · ')
  }
  if (num(stats.skipped)) return 'Takroriy fayl: hech narsa o‘zgarmadi'
  const read = num(stats.read)
  if (read === null) return '—'
  const parts = [`${formatNumber(read)} qator`, `${formatNumber(num(stats.accepted) ?? 0)} qabul`]
  if (num(stats.rejected)) parts.push(`${formatNumber(num(stats.rejected))} rad`)
  if (num(stats.duplicates)) parts.push(`${formatNumber(num(stats.duplicates))} takror kalit`)
  return parts.join(' · ')
}

/** Header drift as words: what is missing or unexpected against the active mapping. */
export function driftText(drift: Record<string, unknown> | null | undefined): string | null {
  if (!drift) return null
  const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : [])
  const parts: string[] = []
  const missing = list(drift.missing)
  const unexpected = list(drift.unexpected)
  if (missing.length) parts.push(`yo‘q ustunlar: ${missing.join(', ')}`)
  if (unexpected.length) parts.push(`kutilmagan ustunlar: ${unexpected.join(', ')}`)
  if (drift.reordered) parts.push('ustunlar tartibi o‘zgargan')
  return parts.length ? parts.join('; ') : null
}

/** Counts of a {key: count} object in a fixed label order, unknown keys last. */
export function countsInOrder(counts: Record<string, number>, order: Record<string, string>): { key: string; label: string; count: number }[] {
  const known = Object.keys(order).filter((k) => k in counts)
  const rest = Object.keys(counts).filter((k) => !(k in order)).sort()
  return [...known, ...rest].map((key) => ({ key, label: order[key] ?? key, count: counts[key] }))
}

export const TABS = ['manbalar', 'toplamlar', 'yuklash', 'hujjatlar', 'metod', 'usul', 'snapshot'] as const
export type Tab = (typeof TABS)[number]

/** Run filters from the URL; an unknown status or a malformed offset falls back to all runs, first page. */
export function parseRunFilters(params: URLSearchParams): RunFilters {
  const offset = Number(params.get('offset') ?? 0)
  const status = params.get('status')
  return {
    source: params.get('source') || null,
    status: (status && status in RUN_STATUS ? status : null),
    offset: Number.isInteger(offset) && offset > 0 ? offset : 0,
  }
}

/** Notes the server gives several sources (e.g. live refresh disabled) are shown once above the table. */
export function sharedNotes(sources: readonly Pick<SourceOut, 'integration_note'>[]): string[] {
  const counts = new Map<string, number>()
  for (const s of sources) if (s.integration_note) counts.set(s.integration_note, (counts.get(s.integration_note) ?? 0) + 1)
  return [...counts].filter(([, n]) => n > 1).map(([note]) => note)
}

/** A parameter value with only the decimals it has (at most four), never padded. */
export function formatParameterValue(value: unknown): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return value === null || value === undefined ? '—' : String(value)
  if (value !== 0 && Math.abs(value) < 1e-4) return value.toExponential(2).replace('.', ',')
  const fraction = String(value).split('.')[1]?.length ?? 0
  return formatNumber(value, Math.min(fraction, 4))
}
