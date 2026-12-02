import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FALLBACK, TOKENS, emissive, fromHsl, readPalette, toHsl } from './palette'

const tokensCss = readFileSync(fileURLToPath(new URL('../../design-system/tokens.css', import.meta.url)), 'utf8')

/** A token's colour in tokens.css (its first definition, the :root one), following var() references. */
function resolveToken(token: string, css = tokensCss, seen: string[] = []): string {
  if (seen.includes(token)) throw new Error(`token cycle: ${[...seen, token].join(' → ')}`)
  const match = css.match(new RegExp(`^\\s*${token}:\\s*([^;]+);`, 'm'))
  if (!match) throw new Error(`${token} is not defined in tokens.css`)
  const value = match[1].replace(/\/\*.*?\*\//g, '').trim()
  const ref = value.match(/^var\((--[\w-]+)\)$/)
  if (ref) return resolveToken(ref[1], css, [...seen, token])
  if (!/^#[0-9a-f]{6}$/i.test(value)) throw new Error(`${token} is not a six-digit colour: ${value}`)
  return value.toLowerCase()
}

afterEach(() => vi.unstubAllGlobals())

describe('palette', () => {
  it('the fallbacks are the tokens: no colour of its own', () => {
    for (const [key, token] of Object.entries(TOKENS)) {
      expect(FALLBACK[key as keyof typeof FALLBACK], token).toBe(resolveToken(token))
    }
  })

  it('resolves a token through var() references to its colour', () => {
    expect(resolveToken('--tz-status-warning', '--tz-status-warning: var(--tz-a);\n--tz-a: var(--tz-b);\n--tz-b: #A9541F;')).toBe('#a9541f')
    expect(() => resolveToken('--tz-x', '--tz-x: var(--tz-x);')).toThrow(/cycle/)
  })

  it('reads the tokens from the host element', () => {
    const values: Record<string, string> = { '--tz-brand-blue': ' #123456', '--tz-text-primary': 'var(--x)' }
    vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: (name: string) => values[name] ?? '' }))
    const el = {} as Element
    expect(readPalette(el).navy).toBe('#123456')
    expect(readPalette(el).graphite).toBe(FALLBACK.graphite)
    expect(readPalette(null)).toEqual(FALLBACK)
  })

  it('an emissive colour keeps the hue and is lit', () => {
    const [h] = toHsl(FALLBACK.warning)
    const [h2, s2, l2] = toHsl(emissive(FALLBACK.warning, 0.58))
    expect(Math.abs(h2 - h)).toBeLessThan(2)
    expect(s2).toBeGreaterThanOrEqual(0.74)
    expect(l2).toBeGreaterThanOrEqual(0.57)
    expect(fromHsl(...toHsl('#4f6eb4'))).toBe('#4f6eb4')
  })
})
