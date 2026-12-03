/// <reference types="node" />
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

/**
 * Directive 15 §4 in the stylesheets landing owns: the design system and Mezon's wrapper. No drop or decorative
 * shadows, no glows, no blur and no decorative gradients. What stays is functional: inset rules (box-shadow: inset),
 * mask fades and repeating patterns such as a dashed rule.
 */
const ROOTS = ['./', '../features/mezon/'].map((path) => fileURLToPath(new URL(path, import.meta.url)))
const SHEETS = ROOTS.flatMap((root) =>
  readdirSync(root, { recursive: true, encoding: 'utf8' })
    .filter((file) => file.endsWith('.css'))
    .map((file) => ({ file, css: readFileSync(join(root, file), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '') })),
)

/** Every `property: value` declaration of a sheet, custom properties included. */
function declarations(css: string): { property: string; value: string }[] {
  return [...css.matchAll(/(-{0,2}[a-z][a-z0-9-]*)\s*:\s*([^;{}]+)/gi)].map((m) => ({ property: m[1].toLowerCase(), value: m[2].trim() }))
}

describe('directive 15 §4 in the design system and Mezon', () => {
  it('finds the stylesheets', () => {
    expect(SHEETS.length).toBeGreaterThan(20)
  })

  it.each(SHEETS.map((s) => [s.file, s.css]))('%s has no shadow, glow, blur or decorative gradient', (_file, css) => {
    for (const { property, value } of declarations(css)) {
      const where = `${property}: ${value}`
      if (property === 'box-shadow') expect(value === 'none' || value.startsWith('inset '), where).toBe(true)
      if (property === 'text-shadow') expect(value, where).toBe('none')
      expect(value, where).not.toMatch(/\b(blur|drop-shadow)\(/)
      if (/gradient\(/.test(value)) {
        const fade = property === 'mask-image' || property === '-webkit-mask-image'
        const pattern = /^repeating-linear-gradient\(/.test(value)
        expect(fade || pattern, where).toBe(true)
      }
    }
  })
})
