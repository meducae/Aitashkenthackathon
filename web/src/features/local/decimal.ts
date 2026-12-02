/**
 * Exact arithmetic on decimal strings ("12916.666666666666", "-83.3333"), so a change recomputed from two source
 * values is the exact difference of the published texts, never a float approximation. Only plain decimal notation is
 * accepted; anything else (exponents, thousands separators, empty) is not a number here.
 */
interface Scaled {
  units: bigint
  scale: number
}

const PLAIN = /^([+-]?)(\d+)(?:\.(\d+))?$/

function parse(text: string): Scaled | null {
  const m = text.trim().match(PLAIN)
  if (!m) return null
  const [, sign, int, frac = ''] = m
  const units = BigInt(int + frac) * (sign === '-' ? -1n : 1n)
  return { units, scale: frac.length }
}

function rescale(value: Scaled, scale: number): bigint {
  return value.units * 10n ** BigInt(scale - value.scale)
}

function render(units: bigint, scale: number): string {
  const negative = units < 0n
  const digits = (negative ? -units : units).toString().padStart(scale + 1, '0')
  const int = digits.slice(0, digits.length - scale)
  const frac = scale > 0 ? digits.slice(digits.length - scale).replace(/0+$/, '') : ''
  const body = frac ? `${int}.${frac}` : int
  return negative && body.replace(/[0.]/g, '') !== '' ? `-${body}` : body
}

export function isDecimal(text: string | null | undefined): text is string {
  return typeof text === 'string' && parse(text) !== null
}

/** a − b, exact. Null when either is not a plain decimal. */
export function subtractDecimal(a: string, b: string): string | null {
  const x = parse(a)
  const y = parse(b)
  if (!x || !y) return null
  const scale = Math.max(x.scale, y.scale)
  return render(rescale(x, scale) - rescale(y, scale), scale)
}

/** Equal as numbers ("13000" = "13000.0"). */
export function decimalsEqual(a: string, b: string): boolean {
  const diff = subtractDecimal(a, b)
  return diff !== null && decimalSign(diff) === 0
}

export function decimalSign(text: string): -1 | 0 | 1 {
  const v = parse(text)
  if (!v || v.units === 0n) return 0
  return v.units < 0n ? -1 : 1
}

/** Canonical form: no trailing fractional zeros, no plus sign ("13000.00" → "13000"). */
export function normalizeDecimal(text: string): string | null {
  const v = parse(text)
  return v ? render(v.units, v.scale) : null
}

/** For drawing only (chart positions); figures are printed from the exact text. */
export function decimalToNumber(text: string): number {
  return Number(text)
}

/**
 * A JSON number from the API as an exact decimal string. Numbers the server serialised from floats print their
 * shortest round-trip form ("13000", "12916.666666666666"); exponent forms are expanded.
 */
export function numberToDecimal(value: number): string | null {
  if (!Number.isFinite(value)) return null
  const text = String(value)
  if (!/e/i.test(text)) return text
  return normalizeDecimal(value.toFixed(20))
}
