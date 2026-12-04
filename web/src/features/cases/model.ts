/**
 * Labels, tones and URL state of the investigation workspace (contracts/investigations.py). Presentation only: the
 * server decides which transitions and actions the current user has on a case.
 */
import type { BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import type { CaseSignalOut, CaseSummary, NoteOut } from './types'

export type CaseStatus = CaseSummary['status']
export type Priority = CaseSummary['priority']
export type NoteKind = NoteOut['kind']

export interface Look {
  label: string
  tone: BadgeTone
  icon: IconName
}

export const STATUSES: readonly CaseStatus[] = [
  'open',
  'in_review',
  'awaiting_evidence',
  'escalated',
  'closed_no_action',
  'closed_referred',
]

export const STATUS: Record<CaseStatus, Look> = {
  open: { label: 'Ochiq', tone: 'info', icon: 'inbox' },
  in_review: { label: 'Ko‘rib chiqilmoqda', tone: 'info', icon: 'eye' },
  awaiting_evidence: { label: 'Dalil kutilmoqda', tone: 'warning', icon: 'hourglass' },
  escalated: { label: 'Yuqoriga yo‘naltirilgan', tone: 'critical', icon: 'arrow-up' },
  closed_no_action: { label: 'Yopilgan: chorasiz', tone: 'neutral', icon: 'check-circle' },
  closed_referred: { label: 'Yopilgan: yuborilgan', tone: 'success', icon: 'send' },
}

/** The action that moves a case into a status, as a button label. */
export const TRANSITION_ACTION: Record<CaseStatus, string> = {
  open: 'Ochiq holatga qaytarish',
  in_review: 'Ko‘rib chiqish',
  awaiting_evidence: 'Dalil kutish',
  escalated: 'Yuqoriga yo‘naltirish',
  closed_no_action: 'Chorasiz yopish',
  closed_referred: 'Vakolatli organga yuborib yopish',
}

/** Statuses that record a decision: they need a reviewer (cases.decide) and the rationale becomes a decision note. */
export const DECISION_STATUSES: ReadonlySet<CaseStatus> = new Set(['escalated', 'closed_no_action', 'closed_referred'])
export const CLOSED_STATUSES: ReadonlySet<CaseStatus> = new Set(['closed_no_action', 'closed_referred'])

export const PRIORITIES: readonly Priority[] = ['high', 'medium', 'low']

export const PRIORITY: Record<Priority, Look> = {
  high: { label: 'Yuqori', tone: 'critical', icon: 'arrow-up' },
  medium: { label: 'O‘rta', tone: 'warning', icon: 'minus' },
  low: { label: 'Past', tone: 'neutral', icon: 'arrow-down' },
}

export const NOTE_KIND: Record<NoteKind, string> = {
  note: 'Izoh',
  alternative_explanation: 'Muqobil izoh',
  decision_rationale: 'Qaror asosi',
  review_comment: 'Nazoratchi izohi',
}

export const FACTOR_STATUS: Record<NonNullable<NoteOut['factor_status']>, string> = {
  tested: 'tekshirildi',
  supported: 'tasdiqlandi',
  unavailable: 'ma’lumot yo‘q',
  unresolved: 'hal qilinmagan',
  rejected: 'rad etildi',
}

export const EVIDENCE_KIND: Record<string, Look> = {
  analysis_result: { label: 'Tahlil natijasi', tone: 'primary', icon: 'chart-bars' },
  chart: { label: 'Grafik', tone: 'primary', icon: 'chart' },
  observation_set: { label: 'Kuzatuvlar', tone: 'primary', icon: 'grid' },
  signal_snapshot: { label: 'Signal nusxasi', tone: 'primary', icon: 'pulse' },
  attachment: { label: 'Ilova fayl', tone: 'neutral', icon: 'document' },
  external_document: { label: 'Tashqi hujjat', tone: 'neutral', icon: 'document' },
}

/** Evidence kinds whose data class the analyst declared (review I1); never shown as a computed class. */
export const DECLARED_CLASS_KINDS: ReadonlySet<string> = new Set(['attachment', 'external_document'])
export const DECLARED_CLASS_LABEL = 'tahlilchi e’lon qilgan sinf'

export const EVENT_LABEL: Record<string, string> = {
  created: 'Tekshiruv ochildi',
  updated: 'Ma’lumotlari o‘zgartirildi',
  status_changed: 'Holat o‘zgardi',
  member_set: 'A’zo tayinlandi',
  member_removed: 'A’zo olib tashlandi',
  note_added: 'Izoh qo‘shildi',
  signal_linked: 'Signal bog‘landi',
  evidence_added: 'Dalil qo‘shildi',
  report_requested: 'Hisobot so‘raldi',
  report_generated: 'Hisobot tayyorlandi',
  // Recorded by the hypothesis engine through investigations/api.py: the exact types of hypotheses/service.py and
  // hypotheses/counterfactual.py.
  'hypothesis.event_created': 'Gipotezalar uchun hodisa yaratildi',
  'hypothesis.run_completed': 'Gipotezalar hisoblandi',
  'hypothesis.reviewed': 'Gipoteza bahosi ko‘rib chiqildi',
  'hypothesis.record_added': 'Tahlilchi dalili qo‘shildi',
  'hypothesis.record_withdrawn': 'Tahlilchi dalili qaytarib olindi',
  'hypothesis.request_reviewed': 'Dalil so‘rovi ko‘rib chiqildi',
  'hypothesis.counterfactual_issued': 'Kontrfaktual sinov topshirildi',
  'hypothesis.counterfactual_compared': 'Kontrfaktual natijalar solishtirildi',
}

export function look<K extends string>(table: Record<K, Look>, key: string, fallback?: Look): Look {
  return (table as Record<string, Look>)[key] ?? fallback ?? { label: key, tone: 'neutral', icon: 'info' }
}

// ------------------------------------------------------------------------------------------------- queue filters

export interface QueueFilters {
  status: CaseStatus | 'active' | null // 'active': every status that is not closed
  priority: Priority | null
  mine: boolean
  q: string
  page: number
}

export const PAGE_SIZE = 25
const ACTIVE: readonly CaseStatus[] = STATUSES.filter((s) => !CLOSED_STATUSES.has(s))

function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | null {
  return value !== null && (allowed as readonly string[]).includes(value) ? (value as T) : null
}

export function parseQueue(params: URLSearchParams): QueueFilters {
  const page = Number(params.get('page'))
  const raw = params.get('status')
  return {
    status: raw === null ? 'active' : raw === 'all' ? null : oneOf<CaseStatus | 'active'>(raw, [...STATUSES, 'active']),
    priority: oneOf(params.get('priority'), PRIORITIES),
    mine: params.get('mine') === '1',
    q: (params.get('q') ?? '').slice(0, 200),
    page: Number.isInteger(page) && page > 0 ? page : 0,
  }
}

/** URL parameters; the default (active cases, page 0) is left out. */
export function queueParams(f: QueueFilters): URLSearchParams {
  const p = new URLSearchParams()
  if (f.status === null) p.set('status', 'all')
  else if (f.status !== 'active') p.set('status', f.status)
  if (f.priority) p.set('priority', f.priority)
  if (f.mine) p.set('mine', '1')
  if (f.q.trim()) p.set('q', f.q.trim())
  if (f.page > 0) p.set('page', String(f.page))
  return p
}

/** Query of GET /cases for the filters. */
export function queueQuery(f: QueueFilters): Record<string, unknown> {
  return {
    status: f.status === 'active' ? ACTIVE : f.status === null ? undefined : [f.status],
    priority: f.priority ? [f.priority] : undefined,
    assignee: f.mine ? 'me' : undefined,
    q: f.q.trim() || undefined,
    limit: PAGE_SIZE,
    offset: f.page * PAGE_SIZE,
  }
}

// ---------------------------------------------------------------------------------------------------- notes

/** Notes with the ones a later note corrects marked as superseded (their text stays visible, struck through). */
export function noteChain(notes: readonly NoteOut[]): { note: NoteOut; supersededBy: NoteOut | null }[] {
  const by = new Map<string, NoteOut>()
  for (const n of notes) if (n.supersedes_id) by.set(n.supersedes_id, n)
  return notes.map((note) => ({ note, supersededBy: by.get(note.id) ?? null }))
}

// ------------------------------------------------------------------------------------------------ signals

export const TIER: Record<string, Look> = {
  high: { label: 'Signal: yuqori', tone: 'critical', icon: 'arrow-up' },
  medium: { label: 'Signal: o‘rta', tone: 'warning', icon: 'minus' },
  low: { label: 'Signal: past', tone: 'neutral', icon: 'arrow-down' },
  info: { label: 'Ma’lumot uchun', tone: 'neutral', icon: 'info' },
}

/** The engine of daily exchange surveillance (surveillance/rules.py METHOD_ID): its signals open in /uzex. */
export const SURVEILLANCE_ENGINE = 'uzex_daily_surveillance'

/** The engines whose signals a case links (ana.screening_runs.method_id); another engine shows its code. */
export const ENGINE_LABEL: Record<string, string> = {
  [SURVEILLANCE_ENGINE]: 'Kunlik narx kuzatuvi',
  cartel_screens: 'Parallel harakat skrininglari',
}

/**
 * Where a linked signal came from: the enterprise series at the episode (when the signal names one seller's series)
 * and the matrix over the signal's period. Synthetic evaluation data opens in evaluation mode.
 */
export function signalDrilldown(s: CaseSignalOut): { href: string; label: string }[] {
  if (s.engine !== SURVEILLANCE_ENGINE || !s.product_key) return []
  const evaluation = s.data_class === 'synthetic_evaluation'
  const out: { href: string; label: string }[] = []
  if (s.entity_id && s.price_type) {
    const p = new URLSearchParams({ dataset: s.dataset_id, product: s.product_key, price_type: s.price_type, date: s.period_end })
    if (evaluation) p.set('eval', '1')
    out.push({ href: `/uzex/${encodeURIComponent(s.entity_id)}?${p}`, label: 'Epizodni ochish' })
  }
  const m = new URLSearchParams({ dataset: s.dataset_id, product: s.product_key, from: s.period_start, to: s.period_end })
  if (s.entity_id) m.set('entity', s.entity_id)
  if (evaluation) m.set('eval', '1')
  out.push({ href: `/uzex?${m}`, label: 'Matritsada ko‘rish' })
  return out
}

/** What a demo case's badge names for assistive technology (decision 53): the sample it is built on. */
export const DEMO_CASE_DESCRIPTION = 'tashkilotchining sintetik birja bitimlari namunasi, haqiqiy bozor maʼlumoti emas'
