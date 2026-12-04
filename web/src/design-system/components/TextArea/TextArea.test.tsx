// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import '../../testing/render'
import { TextArea } from '.'

// Read by path from the web root (vitest's working directory): jsdom gives import.meta.url no file scheme.
const css = readFileSync('src/design-system/components/Field/Field.module.css', 'utf8')
const rule = (selector: string) => css.match(new RegExp(`\\n\\${selector} \\{([^}]*)\\}`))?.[1] ?? ''

describe('TextArea', () => {
  it('renders a labelled, multi-line text box', () => {
    render(<TextArea label="Savol" />)
    expect(screen.getByRole('textbox', { name: 'Savol' }).tagName).toBe('TEXTAREA')
  })

  it('takes the page font, never the browser’s monospace default, and keeps its own line height', () => {
    const body = rule('.textarea')
    expect(body).toMatch(/font: inherit;/)
    // The shorthand resets line-height, so line-height must come after it.
    expect(body.indexOf('font: inherit;')).toBeLessThan(body.indexOf('line-height:'))
  })
})
