/** Token colours resolved for WebGL paint (MapLibre cannot read CSS variables), and the sequential level steps. */
function parseHex(value: string): [number, number, number] | null {
  const hex = value.trim().replace(/^#/, '')
  const full = hex.length === 3 ? [...hex].map((c) => c + c).join('') : hex
  if (!/^[0-9a-f]{6}$/i.test(full)) return null
  return [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16)) as [number, number, number]
}

function toHex(rgb: readonly number[]): string {
  return `#${rgb.map((c) => Math.round(c).toString(16).padStart(2, '0')).join('')}`
}

/** `count` colours from `low` to `high` (inclusive), mixed in sRGB. Unparseable tokens repeat as given. */
export function steps(low: string, high: string, count: number): string[] {
  const a = parseHex(low)
  const b = parseHex(high)
  if (!a || !b || count < 2) return Array.from({ length: count }, (_, i) => (i < count / 2 ? low : high))
  return Array.from({ length: count }, (_, i) => {
    const t = i / (count - 1)
    return toHex(a.map((c, k) => c + (b[k] - c) * t))
  })
}

/** Resolved value of a `--tz-*` token on an element (custom properties compute with their var() references resolved). */
export function token(el: Element, name: string, fallback: string): string {
  const value = getComputedStyle(el).getPropertyValue(name).trim()
  return value || fallback
}
