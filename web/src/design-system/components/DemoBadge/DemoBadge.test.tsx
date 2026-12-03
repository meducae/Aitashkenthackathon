// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import '../../testing/render'
import { DemoBadge } from '.'

describe('DemoBadge', () => {
  it('says "Namuna maʼlumot" with a glyph, and that it is not real market data for assistive technology', () => {
    const { container } = render(<DemoBadge />)
    const badge = container.firstElementChild as HTMLElement
    expect(badge.getAttribute('data-tone')).toBe('neutral')
    expect(badge.getAttribute('data-size')).toBe('sm')
    expect(badge.querySelector('svg')).not.toBeNull()
    expect(screen.getByText('Namuna maʼlumot')).toBeTruthy()
    expect(badge.textContent).toBe('Namuna maʼlumot: sintetik namuna, haqiqiy bozor maʼlumoti emas')
  })

  it('takes a host label and description', () => {
    const { container } = render(
      <DemoBadge label="Namuna" description="tashkilotchining sintetik birja bitimlari" size="md" />,
    )
    const badge = container.firstElementChild as HTMLElement
    expect(badge.getAttribute('data-size')).toBe('md')
    expect(badge.textContent).toBe('Namuna: tashkilotchining sintetik birja bitimlari')
  })
})
