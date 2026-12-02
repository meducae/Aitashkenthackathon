import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { Icon } from '../../design-system/icons/Icon'
import { SkipGlyph } from '../SkipGlyph'

// React renders each path as an opening tag with every attribute, then </path>.
const paths = (html: string) => [...html.matchAll(/<path [^>]*>/g)].map((m) => m[0])

describe('the intro skip glyph', () => {
  it('is the design system arrow-right line glyph, path for path', () => {
    const inline = paths(renderToStaticMarkup(<SkipGlyph />))
    expect(inline).toHaveLength(2)
    expect(inline).toEqual(paths(renderToStaticMarkup(<Icon name="arrow-right" size={24} />)))
  })

  it('is decorative: the button carries the name', () => {
    expect(renderToStaticMarkup(<SkipGlyph />)).toContain('aria-hidden="true"')
  })
})
