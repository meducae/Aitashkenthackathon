/** Labels and small pure helpers of the administration screen. */
import type { BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import type { AdminUser, AuditFilters, Role } from './api'

export type AdminTab = 'foydalanuvchilar' | 'audit' | 'tizim'

/** Each tab needs its own permission; the page lists only the tabs the user holds. */
export const ADMIN_TABS: readonly { id: AdminTab; label: string; permission: string }[] = [
  { id: 'foydalanuvchilar', label: 'Foydalanuvchilar va rollar', permission: 'admin.users' },
  { id: 'audit', label: 'Audit jurnali', permission: 'admin.audit' },
  { id: 'tizim', label: 'Tizim holati', permission: 'admin.system' },
]

export interface Look {
  label: string
  tone: BadgeTone
  icon: IconName
}

const UNKNOWN = (value: string): Look => ({ label: value, tone: 'neutral', icon: 'question' })
export const look = (map: Record<string, Look>, value: string): Look => map[value] ?? UNKNOWN(value)

export const OUTCOME: Record<string, Look> = {
  success: { label: 'Bajarildi', tone: 'success', icon: 'check-circle' },
  denied: { label: 'Rad etildi', tone: 'warning', icon: 'prohibit' },
  error: { label: 'Xato', tone: 'critical', icon: 'critical' },
}

export const OUTCOME_OPTIONS = [
  { id: 'all', label: 'Hammasi' },
  ...Object.entries(OUTCOME).map(([id, l]) => ({ id, label: l.label })),
]

export const JOB_STATUS: Record<string, Look> = {
  queued: { label: 'Navbatda', tone: 'info', icon: 'hourglass' },
  running: { label: 'Bajarilmoqda', tone: 'primary', icon: 'pulse' },
  succeeded: { label: 'Bajarildi', tone: 'success', icon: 'check-circle' },
  failed: { label: 'Muvaffaqiyatsiz', tone: 'critical', icon: 'critical' },
  cancelled: { label: 'Bekor qilindi', tone: 'neutral', icon: 'close-circle' },
}

/** Account state as the server stores it. `now` decides whether a lock is still in force. */
export function accountStates(user: AdminUser, now: Date): Look[] {
  const states: Look[] = []
  if (!user.is_active) states.push({ label: 'O‘chirilgan', tone: 'critical', icon: 'prohibit' })
  else states.push({ label: 'Faol', tone: 'success', icon: 'check-circle' })
  if (user.locked_until && new Date(user.locked_until) > now) states.push({ label: 'Vaqtincha bloklangan', tone: 'warning', icon: 'lock' })
  if (user.must_change_password) states.push({ label: 'Parolni almashtirishi kerak', tone: 'info', icon: 'info' })
  return states
}

export function roleName(roles: readonly Role[] | undefined, code: string): string {
  return roles?.find((r) => r.code === code)?.name ?? code
}

export function sameRoles(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && [...a].sort().join('|') === [...b].sort().join('|')
}

/** Roles in the order of the server's matrix, so the request and the dialog list them the same way. */
export function orderedRoles(roles: readonly Role[] | undefined, codes: Iterable<string>): string[] {
  const chosen = new Set(codes)
  const known = (roles ?? []).map((r) => r.code).filter((c) => chosen.has(c))
  return [...known, ...[...chosen].filter((c) => !known.includes(c))]
}

/** Workspace dates are Tashkent days: a day starts at 00:00 +05:00. */
const TASHKENT = '+05:00'

function nextDay(isoDate: string): string {
  const d = new Date(`${isoDate}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 1)
  return d.toISOString().slice(0, 10)
}

export interface AuditForm {
  action: string
  actor: string
  outcome: string
  /** YYYY-MM-DD, inclusive */
  from: string
  /** YYYY-MM-DD, inclusive */
  to: string
}

export const EMPTY_AUDIT_FORM: AuditForm = { action: '', actor: '', outcome: 'all', from: '', to: '' }

/** The server's query: `since` inclusive, `until` exclusive, so an inclusive end day becomes the next midnight. */
export function auditQuery(form: AuditForm): AuditFilters {
  const q: AuditFilters = {}
  if (form.action.trim()) q.action = form.action.trim()
  if (form.actor.trim()) q.actor = form.actor.trim()
  if (form.outcome !== 'all') q.outcome = form.outcome
  if (form.from) q.since = `${form.from}T00:00:00${TASHKENT}`
  if (form.to) q.until = `${nextDay(form.to)}T00:00:00${TASHKENT}`
  return q
}

/** Audit details as `key: value` lines; nested values stay JSON. */
export function detailLines(details: Record<string, unknown>): string[] {
  return Object.entries(details).map(([k, v]) => `${k}: ${typeof v === 'string' ? v : JSON.stringify(v)}`)
}
