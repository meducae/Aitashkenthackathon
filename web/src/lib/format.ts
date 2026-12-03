/**
 * Number, money and date formatting for the workspace (Uzbek conventions: thin-space thousands, comma decimals,
 * dd.mm.yyyy dates, Asia/Tashkent). Every figure on screen goes through these so tables, charts, tooltips and
 * exports agree. Values that are exact decimals arrive as strings and are formatted without float rounding.
 */
const GROUP = ' ' // narrow no-break space
const DECIMAL = ','

function groupDigits(int: string): string {
  return int.replace(/\B(?=(\d{3})+(?!\d))/g, GROUP)
}

/** Format a number with fixed decimals; null/undefined/NaN print as an en dash. */
export function formatNumber(value: number | string | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || value === '') return '–'
  if (typeof value === 'string') return formatDecimalString(value, decimals)
  if (!Number.isFinite(value)) return '–'
  const sign = value < 0 ? '−' : ''
  const fixed = Math.abs(value).toFixed(decimals)
  const [int, frac] = fixed.split('.')
  return sign + groupDigits(int) + (frac ? DECIMAL + frac : '')
}

/** Exact decimal strings ("304547938.40") formatted without converting through float. */
export function formatDecimalString(value: string, decimals = 2): string {
  const m = value.trim().match(/^(-?)(\d+)(?:\.(\d+))?$/)
  if (!m) return value
  const [, neg, int, frac = ''] = m
  let digits = frac.padEnd(decimals, '0').slice(0, decimals)
  let whole = int
  // Round half-even on the dropped digits only when there are any (display rounding).
  if (frac.length > decimals) {
    const next = Number(frac[decimals])
    const rest = frac.slice(decimals + 1).replace(/0+$/, '')
    const lastKept = decimals > 0 ? Number(digits[decimals - 1]) : Number(int[int.length - 1])
    const roundUp = next > 5 || (next === 5 && (rest.length > 0 || lastKept % 2 === 1))
    if (roundUp) {
      const scaled = BigInt(whole + digits) + 1n
      const s = scaled.toString().padStart(decimals + 1, '0')
      whole = s.slice(0, s.length - decimals) || '0'
      digits = decimals > 0 ? s.slice(s.length - decimals) : ''
    }
  }
  return (neg ? '−' : '') + groupDigits(whole) + (decimals > 0 ? DECIMAL + digits : '')
}

/** Compact large values: 1,2 mln · 3,4 mlrd · 5,6 trln (Uzbek abbreviations). */
export function formatCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '–'
  const abs = Math.abs(value)
  const units: [number, string][] = [
    [1e12, 'trln'],
    [1e9, 'mlrd'],
    [1e6, 'mln'],
    [1e3, 'ming'],
  ]
  for (const [size, label] of units) {
    if (abs >= size) return `${formatNumber(value / size, abs / size >= 100 ? 0 : 1)} ${label}`
  }
  return formatNumber(value, abs < 10 ? 2 : 0)
}

export function formatPercent(value: number | null | undefined, decimals = 1, signed = true): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '–'
  const sign = signed && value > 0 ? '+' : ''
  return `${sign}${formatNumber(value, decimals)}%`
}

export function formatPoints(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '–'
  const sign = value > 0 ? '+' : ''
  return `${sign}${formatNumber(value, decimals)} f.p.`
}

/** Money with its unit, e.g. "905 029 so‘m/t". */
export function formatMoney(value: number | string | null | undefined, unit = 'so‘m', decimals = 0): string {
  const n = formatNumber(value, decimals)
  return n === '–' ? n : `${n} ${unit}`
}

const pad = (n: number) => String(n).padStart(2, '0')

/** ISO date (YYYY-MM-DD) or timestamp to dd.mm.yyyy; calendar dates are not shifted by time zones. */
export function formatDate(value: string | Date | null | undefined): string {
  if (!value) return '–'
  if (typeof value === 'string') {
    const m = value.match(/^(\d{4})-(\d{2})-(\d{2})/)
    if (m && value.length <= 10) return `${m[3]}.${m[2]}.${m[1]}`
    value = new Date(value)
  }
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Tashkent',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).formatToParts(value)
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? ''
  return `${get('day')}.${get('month')}.${get('year')}`
}

export function formatDateTime(value: string | Date | null | undefined): string {
  if (!value) return '–'
  const date = typeof value === 'string' ? new Date(value) : value
  const time = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Tashkent',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
  return `${formatDate(date)} ${time}`
}

const MONTHS_UZ = ['yan', 'fev', 'mar', 'apr', 'may', 'iyn', 'iyl', 'avg', 'sen', 'okt', 'noy', 'dek']

/** Short month label for axes: "mar 2025". */
export function formatMonth(value: string | Date): string {
  const d = typeof value === 'string' ? new Date(`${value.slice(0, 10)}T00:00:00Z`) : value
  return `${MONTHS_UZ[d.getUTCMonth()]} ${d.getUTCFullYear()}`
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return '–'
  if (ms < 1000) return `${Math.round(ms)} ms`
  if (ms < 60_000) return `${formatNumber(ms / 1000, 1)} s`
  const m = Math.floor(ms / 60_000)
  const s = Math.round((ms % 60_000) / 1000)
  return `${m} min ${pad(s)} s`
}
