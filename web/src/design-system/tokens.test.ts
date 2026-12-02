/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const css = readFileSync(fileURLToPath(new URL('./tokens.css', import.meta.url)), 'utf8')

/** The declarations of the first rule whose selector is exactly `selector`. */
function block(selector: string): string {
  const start = css.indexOf(`${selector} {`)
  expect(start, selector).toBeGreaterThanOrEqual(0)
  return css.slice(start, css.indexOf('}', start))
}

describe('workspace tokens (directive 08)', () => {
  it('keeps workspace radii inside README decision 28: 6 px controls and tags, 8 px panels, at most 12 px', () => {
    const body = block("html[data-surface='workspace']")
    const radii = [...body.matchAll(/--tz-radius-[a-z0-9-]+:\s*(\d+)px/g)].map((m) => Number(m[1]))
    expect(radii.length).toBeGreaterThan(10)
    expect(Math.max(...radii)).toBeLessThanOrEqual(12)
    expect(body).toMatch(/--tz-radius-button:\s*6px/)
    expect(body).toMatch(/--tz-radius-tag:\s*6px/)
    expect(body).toMatch(/--tz-radius-panel:\s*8px/)
    expect(body).toMatch(/--tz-radius-dialog:\s*12px/)
  })

  it('defines the four panel levels, the simulation surface and no shadows', () => {
    const root = block(':root')
    for (const level of ['primary', 'secondary', 'utility', 'inspector']) {
      expect(root).toMatch(new RegExp(`--tz-panel-${level}-bg:`))
    }
    expect(root).toMatch(/--tz-color-sim-surface:/)
    expect(root).toMatch(/--tz-chart-sim:/)
    for (const m of root.matchAll(/--tz-shadow-[a-z]+:\s*([^;]+);/g)) expect(m[1].trim()).toBe('none')
  })
})

/** WCAG 2.2 relative luminance contrast of two #rrggbb colours. */
function contrast(a: string, b: string): number {
  const lum = (hex: string) => {
    const [r, g, bl] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl
  }
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

/** A :root token's value with var() references followed, as the browser resolves it on html. */
function resolve(name: string, root: string, depth = 0): string {
  const m = root.match(new RegExp(`\\n\\s*${name}:\\s*([^;]+);`))
  expect(m, name).not.toBeNull()
  const value = m![1].replace(/\/\*.*?\*\//g, '').trim()
  const ref = value.match(/^var\((--[a-z0-9-]+)\)$/)
  if (ref && depth < 10) return resolve(ref[1], root, depth + 1)
  expect(value, `${name} = ${value}`).toMatch(/^#[0-9a-f]{6}$/i)
  return value
}

describe('token contrast (WCAG 2.2 AA, the ratios recorded in docs/design/DESIGN_SYSTEM.md §0)', () => {
  const root = block(':root')
  const TEXT: [string, string][] = [
    ['--tz-color-ink', '--tz-color-surface'],
    ['--tz-color-ink', '--tz-color-canvas'],
    ['--tz-color-ink-2', '--tz-color-surface'],
    ['--tz-color-ink-3', '--tz-color-surface'],
    ['--tz-color-ink-3', '--tz-color-canvas'],
    ['--tz-color-ink-3', '--tz-color-surface-sunken'],
    ['--tz-color-ink-3', '--tz-color-sim-surface'],
    ['--tz-color-on-primary', '--tz-color-primary-fill'],
    ['--tz-color-on-primary', '--tz-color-primary-hover'],
    ['--tz-color-primary', '--tz-color-primary-soft'],
    ['--tz-color-on-cta', '--tz-color-cta'],
    ['--tz-color-info', '--tz-color-surface'],
    ['--tz-color-ai-text', '--tz-color-ai-soft'],
    ['--tz-color-warning', '--tz-color-warning-soft'],
    ['--tz-color-critical', '--tz-color-critical-soft'],
    ['--tz-color-success', '--tz-color-success-soft'],
    ['--tz-color-sim-text', '--tz-color-sim-surface'],
    ['--tz-shell-text', '--tz-shell-bg'],
    ['--tz-shell-text-2', '--tz-shell-bg'],
    ['--tz-shell-text-2', '--tz-shell-hover'],
    ['--tz-shell-text-2', '--tz-shell-active'],
  ]
  it.each(TEXT)('%s on %s reaches 4.5:1', (fg, bg) => {
    expect(contrast(resolve(fg, root), resolve(bg, root))).toBeGreaterThanOrEqual(4.5)
  })

  const NON_TEXT: [string, string][] = [
    ['--tz-color-border-strong', '--tz-color-surface'],
    ['--tz-color-border-strong', '--tz-color-canvas'],
    ['--tz-shell-accent', '--tz-shell-bg'],
    ['--tz-shell-accent', '--tz-shell-active'],
  ]
  it.each(NON_TEXT)('%s on %s reaches 3:1 (control edges, focus and markers)', (fg, bg) => {
    expect(contrast(resolve(fg, root), resolve(bg, root))).toBeGreaterThanOrEqual(3)
  })
})

describe('tabular figures in the workspace stylesheets', () => {
  // The font shorthand resets font-variant-numeric, so every rule that sets it restores tabular figures.
  it.each(['./layout/workspace.module.css', '../workspace/WorkspaceLayout.module.css'])('%s restores them after each font shorthand', (path) => {
    const sheet = readFileSync(fileURLToPath(new URL(path, import.meta.url)), 'utf8')
    const rules = [...sheet.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((r) => /(^|[\s;])font:/.test(r[2]))
    expect(rules.length).toBeGreaterThan(0)
    for (const [, selector, body] of rules) expect(body, selector.trim()).toMatch(/font-variant-numeric:\s*tabular-nums/)
  })
})
