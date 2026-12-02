/**
 * Mezon's colours come from the design tokens, read from the host element at mount, so the mascot follows the palette
 * (and its retuning) without code changes. Body tones use the light theme's semantic tokens (mascot hosts are light
 * surfaces; under the opt-in dark theme they would invert); accents use the status tokens. WebGL needs colour values, not CSS variables, so the tokens
 * are resolved here; the static SVG uses the CSS variables directly.
 *
 * FALLBACK mirrors design-system/tokens.css for environments without the stylesheet (tests); a test keeps them equal.
 */

export const TOKENS = {
  graphite: '--tz-text-primary', // body: matte graphite-navy
  navy: '--tz-brand-blue', // shell plates: satin navy
  trim: '--tz-status-neutral', // joints and pods
  light: '--tz-surface-secondary', // key light
  accent: '--tz-brand-blue-tint', // visor, core and ring emission (cobalt), lifted towards cyan for light
  warning: '--tz-status-warning', // amber, the warning state only
  critical: '--tz-status-negative', // the error state only
} as const

export type PaletteKey = keyof typeof TOKENS
export type Palette = Record<PaletteKey, string>

export const FALLBACK: Palette = {
  graphite: '#0f1a2e',
  navy: '#002c7d',
  trim: '#5b6577',
  light: '#f4f6f9',
  accent: '#4f6eb4',
  warning: '#9a5200',
  critical: '#c8102e',
}

const HEX = /^#([0-9a-f]{6})$/i

export function readPalette(element: Element | null): Palette {
  const style = element && typeof getComputedStyle === 'function' ? getComputedStyle(element) : null
  const out = { ...FALLBACK }
  for (const key of Object.keys(TOKENS) as PaletteKey[]) {
    const value = style?.getPropertyValue(TOKENS[key]).trim().toLowerCase()
    if (value && HEX.test(value)) out[key] = value
  }
  return out
}

/** [h 0-360, s 0-1, l 0-1] of a #rrggbb colour. */
export function toHsl(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.slice(1), 16)
  const r = ((n >> 16) & 255) / 255
  const g = ((n >> 8) & 255) / 255
  const b = (n & 255) / 255
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  const l = (max + min) / 2
  if (max === min) return [0, 0, l]
  const d = max - min
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min)
  const h = max === r ? (g - b) / d + (g < b ? 6 : 0) : max === g ? (b - r) / d + 2 : (r - g) / d + 4
  return [h * 60, s, l]
}

export function fromHsl(h: number, s: number, l: number): string {
  const k = (n: number) => (n + h / 30) % 12
  const a = s * Math.min(l, 1 - l)
  const f = (n: number) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)))
  const hex = (x: number) =>
    Math.round(Math.max(0, Math.min(1, x)) * 255)
      .toString(16)
      .padStart(2, '0')
  return `#${hex(f(0))}${hex(f(8))}${hex(f(4))}`
}

/**
 * An emissive version of a token colour: the same hue, saturated and lifted to a light that reads as lit on a dark
 * visor. `hueShift` moves the cobalt accent a little towards cyan, as the art direction asks.
 */
export function emissive(hex: string, lightness = 0.62, hueShift = 0): string {
  const [h, s, l] = toHsl(hex)
  return fromHsl((h + hueShift + 360) % 360, Math.max(s, 0.75), Math.max(l, lightness))
}
