// @vitest-environment jsdom
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import '../../testing/render'
import { PageHeader } from '.'

describe('PageHeader', () => {
  it('keeps the description to its line and opens longer copy behind "Batafsil"', () => {
    render(<PageHeader title="UZEX kuzatuvi" description="Korxona × sana matritsasi." details={<p>Rang faqat shartni bildiradi.</p>} />)
    expect(screen.getByRole('heading', { level: 1, name: 'UZEX kuzatuvi' })).toBeTruthy()
    const more = screen.getByRole('button', { name: 'Batafsil' })
    expect(more.getAttribute('aria-expanded')).toBe('false')
    const details = document.getElementById(more.getAttribute('aria-controls')!)!
    expect(details.hidden).toBe(true)
    fireEvent.click(more)
    expect(more.getAttribute('aria-expanded')).toBe('true')
    expect(more.textContent).toBe('Yopish')
    expect(details.hidden).toBe(false)
    expect(details.textContent).toBe('Rang faqat shartni bildiradi.')
  })

  it('has no toggle without details', () => {
    render(<PageHeader title="Muhim tovarlar" description="Ikki huquqiy ro‘yxat." />)
    expect(screen.queryByRole('button')).toBeNull()
  })
})
