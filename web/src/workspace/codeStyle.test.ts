import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const read = (path: string) => readFileSync(fileURLToPath(new URL(path, import.meta.url)), 'utf8')

describe('inline code styles', () => {
  it('keeps the intro theme code rule off the workspace and gives the workspace token chips', () => {
    const intro = read('../index.css')
    const workspace = read('./workspace.css')
    // A bare `code {}` in the intro sheet paints its dark ink and surface on workspace screens (dark text on black).
    expect(intro).not.toMatch(/^code\s*\{/m)
    expect(intro).toContain(":where(html:not([data-surface='workspace'])) code {")
    const rule = workspace.match(/:where\(html\[data-surface='workspace'\]\) code \{([^}]*)\}/)
    expect(rule).not.toBeNull()
    expect(rule![1]).toContain('var(--tz-color-surface-sunken)')
    expect(rule![1]).toContain('var(--tz-color-ink-2)')
    expect(rule![1]).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(/i)
  })
})
