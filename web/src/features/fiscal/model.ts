/**
 * Pure helpers for /cheklar: labels for reliability states and signal classes, and the transcription draft of a
 * receipt (exact amounts as strings, never floats) with its validation and request body.
 */
import type { BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import { formatDecimalString } from '../../lib/format'
import type { AnalyticResult, ManualLineIn, ReceiptCheckIn, ReceiptLinkOut, SourceId } from './api'

/** An amount in so‘m as the server sent it (a decimal string), never through a float. */
export function money(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${formatDecimalString(String(value), 2)} so‘m`
}

export type ResultTableData = NonNullable<AnalyticResult['tables']>[number]
type Row = unknown[]

export function tableOf(result: AnalyticResult | undefined, name: string): ResultTableData | null {
  return result?.tables?.find((t) => t.name === name) ?? null
}

/** The value of a named column in a row of `table`, or undefined when the column is absent. */
export function cell(table: ResultTableData, row: Row, name: string): unknown {
  const i = table.columns.findIndex((c) => c.name === name)
  return i < 0 ? undefined : row[i]
}

export interface Look {
  label: string
  tone: BadgeTone
  icon: IconName
}

/** The two receipt paths; each is its own data class and they are never mixed in one view. */
export const SOURCE_OPTIONS: { id: SourceId; label: string }[] = [
  { id: 'soliq_receipt_check', label: 'Ochiq chek tekshiruvi' },
  { id: 'soliq_fiscal', label: 'Ruxsatli eksport' },
]

export const STATE_LOOK: Record<string, Look> = {
  verified: { label: 'Organ tasdiqlagan', tone: 'success', icon: 'verified' },
  accepted: { label: 'Qabul qilingan', tone: 'success', icon: 'check-circle' },
  accepted_with_limitations: { label: 'Cheklov bilan qabul', tone: 'info', icon: 'info' },
  pending_verification: { label: 'Tekshiruv kutilmoqda', tone: 'neutral', icon: 'hourglass' },
  quarantined: { label: 'Karantinda', tone: 'warning', icon: 'warning' },
  corrected: { label: 'Tuzatilgan', tone: 'neutral', icon: 'edit' },
  reversed: { label: 'To‘liq qaytarilgan', tone: 'neutral', icon: 'refund' },
  rejected: { label: 'Rad etilgan', tone: 'critical', icon: 'critical' },
}

export function stateLook(state: string): Look {
  return STATE_LOOK[state] ?? { label: state, tone: 'neutral', icon: 'status' }
}

/** Display order of reliability states: eligible first, then pending, held and closed. */
export const STATE_ORDER: readonly string[] = Object.keys(STATE_LOOK)

export type StateRole = 'eligible' | 'caution' | 'critical' | 'muted'

/** Chart role of a state; whether it enters analysis comes from the server's `eligible` column, not from here. */
export function stateRole(state: string, eligible: boolean): StateRole {
  if (state === 'rejected') return 'critical'
  if (state === 'quarantined') return 'caution'
  return eligible ? 'eligible' : 'muted'
}

export const SIGNAL_CLASS_LABEL: Record<string, string> = {
  validation_failure: 'Tekshiruv xatosi',
  consistency_conflict: 'Izchillik ziddiyati',
  statistical_anomaly: 'Statistik g‘ayrioddiylik (xato emas)',
}

export const SEVERITY_TONE: Record<string, BadgeTone> = {
  high: 'critical',
  medium: 'warning',
  low: 'info',
  info: 'neutral',
}

export const SEVERITY_LABEL: Record<string, string> = { high: 'yuqori', medium: 'o‘rta', low: 'past', info: 'ma’lumot' }

export const KIND_LABEL: Record<string, string> = {
  sale: 'Sotuv (Xarid)',
  refund: 'Qaytarish',
  advance: 'Bo‘nak',
  credit: 'Kredit',
  correction: 'Tuzatish',
}

export const SELLER_KINDS = [
  { id: 'unknown', label: 'Noma’lum' },
  { id: 'legal_entity', label: 'Yuridik shaxs' },
  { id: 'individual_entrepreneur', label: 'Yakka tartibdagi tadbirkor' },
] as const

/** Units the server can normalize (canon.UNITS); anything else is kept but flagged FV09. */
export const UNITS = [
  { id: 'dona', label: 'dona' },
  { id: 'kg', label: 'kg' },
  { id: 'g', label: 'g' },
  { id: 'l', label: 'l' },
  { id: 'ml', label: 'ml' },
  { id: 'm', label: 'm' },
] as const

export const REVIEW_DECISIONS = [
  { id: 'accept', label: 'Qabul qilish' },
  { id: 'accept_with_limitations', label: 'Cheklov bilan qabul qilish' },
  { id: 'quarantine', label: 'Karantinga olish' },
  { id: 'reject', label: 'Rad etish' },
  { id: 'restore', label: 'Qarorni bekor qilish (qoidalar bo‘yicha holat)' },
] as const

/** The URL when it is an official receipt page (https://ofd.soliq.uz), else null: evidence links are rendered only
 * for that host, whatever a stored evidence field holds. */
export function officialReceiptUrl(url: unknown): string | null {
  if (typeof url !== 'string') return null
  try {
    return new URL(url).origin === 'https://ofd.soliq.uz' ? url : null
  } catch {
    return null
  }
}

// ------------------------------------------------------------------------------------------------- amounts
const AMOUNT = /^\d{1,13}([.,]\d{1,2})?$/
const QUANTITY = /^\d{1,11}([.,]\d{1,3})?$/

/** "14 500,5" -> "14500.50"; null when not an exact non-negative amount with at most 2 decimals. */
export function normalizeAmount(text: string): string | null {
  const t = text.replace(/[\s  ]/g, '')
  if (!AMOUNT.test(t)) return null
  const [whole, frac = ''] = t.replace(',', '.').split('.')
  return `${BigInt(whole)}.${frac.padEnd(2, '0')}`
}

/** "1,5" -> "1.500"; null when not a positive quantity with at most 3 decimals. */
export function normalizeQuantity(text: string): string | null {
  const t = text.replace(/[\s  ]/g, '')
  if (!QUANTITY.test(t)) return null
  const [whole, frac = ''] = t.replace(',', '.').split('.')
  const value = `${BigInt(whole)}.${frac.padEnd(3, '0')}`
  return /^0\.000$/.test(value) ? null : value
}

function cents(amount: string): bigint {
  const [whole, frac] = amount.split('.')
  return BigInt(whole) * 100n + BigInt(frac)
}

function fromCents(value: bigint): string {
  const sign = value < 0n ? '-' : ''
  const abs = value < 0n ? -value : value
  return `${sign}${abs / 100n}.${(abs % 100n).toString().padStart(2, '0')}`
}

// ------------------------------------------------------------------------------------------------- draft
export interface DraftLine {
  key: number
  product_name: string
  mxik_code: string
  quantity: string
  unit: string
  line_amount: string
  line_discount: string
  product_id: string | null
  confirmed: boolean
}

export interface Draft {
  fiscal_sign: string
  purchased_at: string // "YYYY-MM-DD HH:MM", Tashkent time; only when the link has no readable time
  merchant_tin: string
  seller_kind: string
  branch_code: string
  district: string
  total_amount: string
  discount_amount: string
  cash_amount: string
  card_amount: string
  lines: DraftLine[]
  attested: boolean
}

export function emptyLine(key: number): DraftLine {
  return { key, product_name: '', mxik_code: '', quantity: '1', unit: 'dona', line_amount: '', line_discount: '', product_id: null, confirmed: false }
}

export function emptyDraft(): Draft {
  return {
    fiscal_sign: '',
    purchased_at: '',
    merchant_tin: '',
    seller_kind: 'unknown',
    branch_code: '',
    district: '',
    total_amount: '',
    discount_amount: '',
    cash_amount: '',
    card_amount: '',
    lines: [emptyLine(1)],
    attested: false,
  }
}

/** The sum of the entered line amounts, or null while any amount is not a valid number. */
export function linesTotal(lines: readonly DraftLine[]): string | null {
  let sum = 0n
  for (const line of lines) {
    const amount = normalizeAmount(line.line_amount)
    if (amount === null) return null
    sum += cents(amount)
  }
  return fromCents(sum)
}

const LOCAL_TIME = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2})$/

/** "2026-11-30 18:30" (Tashkent) -> "2026-11-30T18:30:00+05:00"; null when not in that form or not a real time. */
export function tashkentTime(text: string): string | null {
  const m = LOCAL_TIME.exec(text.trim())
  if (!m) return null
  const iso = `${m[1]}T${m[2]}:${m[3]}:00+05:00`
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  const back = new Date(date.getTime() + 5 * 3600_000).toISOString()
  return back.startsWith(`${m[1]}T${m[2]}:${m[3]}`) ? iso : null
}

export interface DraftCheck {
  problems: string[] // block submission
  warnings: string[] // shown; the server records the matching integrity signal
}

export function checkDraft(draft: Draft, link: ReceiptLinkOut): DraftCheck {
  const problems: string[] = []
  const warnings: string[] = []
  if (!link.fiscal_sign && !draft.fiscal_sign.trim()) problems.push('Havolada fiskal belgi yo‘q: uni chekdan kiriting.')
  if (!link.issued_at && tashkentTime(draft.purchased_at) === null) {
    problems.push('Chek vaqtini “YYYY-MM-DD HH:MM” ko‘rinishida kiriting (Toshkent vaqti).')
  }
  if (!/^(\d{9}|\d{14})$/.test(draft.merchant_tin.trim())) problems.push('Sotuvchi STIR: 9 yoki 14 raqam.')
  if (draft.merchant_tin.trim().length === 14 && draft.seller_kind === 'legal_entity') {
    problems.push('14 raqamli STIR yakka tartibdagi tadbirkorniki: sotuvchi turini tuzating.')
  }
  const total = normalizeAmount(draft.total_amount)
  if (total === null) problems.push('JAMI summani kiriting (masalan 29000 yoki 29000,50).')
  for (const [label, value] of [
    ['Chegirma', draft.discount_amount],
    ['Naqd', draft.cash_amount],
    ['Plastik karta', draft.card_amount],
  ] as const) {
    if (value.trim() && normalizeAmount(value) === null) problems.push(`${label}: summa noto‘g‘ri.`)
  }
  if (draft.lines.length === 0) problems.push('Kamida bitta satr kiriting.')
  draft.lines.forEach((line, i) => {
    const n = i + 1
    if (!line.product_name.trim()) problems.push(`${n}-satr: mahsulot nomi bo‘sh.`)
    if (normalizeQuantity(line.quantity) === null) problems.push(`${n}-satr: miqdor musbat son bo‘lishi kerak.`)
    if (normalizeAmount(line.line_amount) === null) problems.push(`${n}-satr: summa noto‘g‘ri.`)
    if (line.line_discount.trim() && normalizeAmount(line.line_discount) === null) {
      problems.push(`${n}-satr: chegirma noto‘g‘ri.`)
    }
    if (line.mxik_code.trim() && !/^\d{1,40}$/.test(line.mxik_code.trim())) {
      problems.push(`${n}-satr: MXIK kodi faqat raqamlardan iborat.`)
    }
    if (line.product_id && !line.mxik_code.trim()) problems.push(`${n}-satr: reyestr tovariga bog‘lash uchun MXIK kodi kerak.`)
    if (!line.confirmed) problems.push(`${n}-satr: rasmiy sahifa bilan solishtirib tasdiqlang.`)
  })
  if (!draft.attested) problems.push('Rasmiy chek sahifasini ochib solishtirganingizni tasdiqlang.')
  const sum = linesTotal(draft.lines)
  if (total !== null && sum !== null && total !== sum) {
    warnings.push(
      `Satrlar yig‘indisi (${sum}) JAMI (${total}) dan farq qiladi. Chekdagidek kiriting: farq bo‘lsa, chek “Chek jami” (FV04) signali bilan karantinga tushadi.`,
    )
  }
  const paid = [draft.cash_amount, draft.card_amount].filter((v) => v.trim()).map(normalizeAmount)
  const discounts = [draft.discount_amount, ...draft.lines.map((l) => l.line_discount)].filter((v) => v.trim()).map(normalizeAmount)
  if (total !== null && paid.length > 0 && !paid.includes(null) && !discounts.includes(null)) {
    const payable = cents(total) - discounts.reduce((acc, d) => acc + cents(d ?? '0.00'), 0n)
    const payments = paid.reduce((acc, p) => acc + cents(p ?? '0.00'), 0n)
    if (payable !== payments) {
      warnings.push(
        `To‘lovlar (${fromCents(payments)}) JAMI dan chegirmalar ayirilgandagi summaga (${fromCents(payable)}) teng emas: chek “To‘lovlar mosligi” (FV05) signalini oladi.`,
      )
    }
  }
  return { problems, warnings }
}

function optionalAmount(text: string): string | null {
  return text.trim() ? normalizeAmount(text) : null
}

/** The request body (only after checkDraft found no problems). */
export function toRequest(draft: Draft, link: ReceiptLinkOut): ReceiptCheckIn {
  const lines: ManualLineIn[] = draft.lines.map((line, i) => ({
    line_no: i + 1,
    product_name: line.product_name.trim(),
    mxik_code: line.mxik_code.trim() || null,
    quantity: normalizeQuantity(line.quantity) ?? '0',
    unit: line.unit,
    line_amount: normalizeAmount(line.line_amount) ?? '0',
    line_discount: optionalAmount(line.line_discount) ?? '0.00',
    product_id: line.mxik_code.trim() ? line.product_id : null,
    confirmed: line.confirmed,
  }))
  return {
    url: link.url,
    fiscal_sign: link.fiscal_sign ? null : draft.fiscal_sign.trim(),
    purchased_at: link.issued_at ? null : tashkentTime(draft.purchased_at),
    receipt_kind: 'sale',
    merchant_tin: draft.merchant_tin.trim(),
    seller_kind: draft.seller_kind as ReceiptCheckIn['seller_kind'],
    branch_code: draft.branch_code.trim() || null,
    district: draft.district.trim() || null,
    total_amount: normalizeAmount(draft.total_amount) ?? '0',
    discount_amount: optionalAmount(draft.discount_amount) ?? '0.00',
    cash_amount: optionalAmount(draft.cash_amount),
    card_amount: optionalAmount(draft.card_amount),
    lines,
    attested: draft.attested,
    entry_method: 'manual',
  }
}
