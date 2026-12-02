import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FALLBACK, TOKENS, emissive, fromHsl, readPalette, toHsl } from './palette'

const tokensCss = readFileSync(fileURLToPath(new URL('../../design-system/tokens.css', import.meta.url)), 'utf8')

afterEach(() => vi.unstubAllGlobals())

describe('palette', () => {
  it('the fallbacks are the tokens: no colour of its own', () => {
    for (const [key, token] of Object.entries(TOKENS)) {
      const match = tokensCss.match(new RegExp(`${token}:\\s*(#[0-9a-fA-F]{6})`))
      expect(match, token).not.toBeNull()
      expect(FALLBACK[key as keyof typeof FALLBACK]).toBe(match![1].toLowerCase())
    }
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
