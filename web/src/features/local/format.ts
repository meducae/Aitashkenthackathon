/** Display helpers of the district workspace, on top of lib/format (exact decimals, tabular figures). */
import { formatDecimalString } from '../../lib/format'
import { decimalSign } from './decimal'
import type { DisplayChange } from './model'

const MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr']

/** "2026-11-25" → "25-noyabr 2026". */
export function formatDayUz(iso: string | null | undefined): string {
  const m = iso?.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (!m) return '–'
  return `${Number(m[3])}-${MONTHS[Number(m[2]) - 1]} ${m[1]}`
}

/** "2026-11-25" → "25-noyabr". */
export function formatDayMonthUz(iso: string | null | undefined): string {
  const m = iso?.match(/^\d{4}-(\d{2})-(\d{2})/)
  return m ? `${Number(m[2])}-${MONTHS[Number(m[1]) - 1]}` : '–'
}

/**
 * A week named by its seven days, for a weekly period whose source day is not known: "2026-11-23" → "23–29-noyabr 2026
 * haftasi"; across months "30-noyabr – 6-dekabr 2026 haftasi"; across years "29-dekabr 2025 – 4-yanvar 2026 haftasi".
 */
export function formatWeekUz(iso: string | null | undefined): string {
  const m = iso?.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (!m) return '–'
  const start = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])))
  const end = new Date(start.getTime() + 6 * 86_400_000)
  const [y1, m1, d1] = [start.getUTCFullYear(), start.getUTCMonth(), start.getUTCDate()]
  const [y2, m2, d2] = [end.getUTCFullYear(), end.getUTCMonth(), end.getUTCDate()]
  if (y1 !== y2) return `${d1}-${MONTHS[m1]} ${y1} – ${d2}-${MONTHS[m2]} ${y2} haftasi`
  if (m1 !== m2) return `${d1}-${MONTHS[m1]} – ${d2}-${MONTHS[m2]} ${y2} haftasi`
  return `${d1}–${d2}-${MONTHS[m2]} ${y2} haftasi`
}

/** How every price and change on this screen is rounded for display (lib/format rounds exact decimals half to even). */
export const ROUNDING_RULE = 'butun so‘mgacha yaxlitlangan, yarmi juft songa'

/** A price in whole so‘m (exact text in, rounded half to even). */
export function formatPrice(value: string): string {
  return formatDecimalString(value, 0)
}

/** An exact decimal with every digit kept, in Uzbek notation: "-83333.3333" → "−83 333,3333". */
export function exactText(value: string): string {
  const m = value.trim().match(/^-?\d+(?:\.(\d+))?$/)
  return m ? formatDecimalString(value, m[1]?.length ?? 0) : value.replace(/^-/, '−')
}

/**
 * An exact decimal in the notation of the source rows it is computed from, for an equation beside their verbatim text:
 * every digit and the point kept; only the minus sign is typographic.
 */
export function sourceText(value: string): string {
  return value.replace(/^-/, '−')
}

export const DIRECTION_MARK: Record<DisplayChange['direction'], string> = { up: '▲', down: '▼', flat: '=' }
export const DIRECTION_WORD: Record<DisplayChange['direction'], string> = { up: 'o‘sish', down: 'pasayish', flat: 'o‘zgarmagan' }

/**
 * Signed change in whole so‘m: "+250", "−83", "0". A non-zero change that rounds to zero keeps two decimals so it is
 * never shown as no change.
 */
export function formatChange(value: string): string {
  const sign = decimalSign(value)
  if (sign === 0) return '0'
  let text = formatDecimalString(value, 0)
  if (/^−?0$/.test(text)) text = formatDecimalString(value, 2)
  return sign > 0 ? `+${text}` : text
}

/** Text for assistive technology: "pasayish, −83 so‘m/kg". */
export function changeSpoken(change: DisplayChange): string {
  return `${DIRECTION_WORD[change.direction]}, ${formatChange(change.value)} ${change.unit}`
}

/**
 * A value from the link as shown back to the user: verbatim (React escapes it), cut at 40 characters, never inside one;
 * control and direction-override characters become «�» so they cannot reorder or hide the text around them.
 */
export function linkText(value: string): string {
  const chars = Array.from(value.replace(/[\p{Cc}\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/gu, '\ufffd'))
  return chars.length > 40 ? `${chars.slice(0, 40).join('')}…` : chars.join('')
}
