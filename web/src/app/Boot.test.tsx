// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { lazy } from 'react'
import { afterEach, describe, expect, it } from 'vitest'
import { footer, PRODUCT_NAME } from '../content'
import { Boot, SPLASH_STILL } from './Boot'

// A lazy component whose code never arrives: the boundary keeps its fallback.
const Pending = lazy(() => new Promise<never>(() => {}))

afterEach(cleanup)

describe('Boot', () => {
  it('with splash, shows the emblem still with the product name, the loading state and the disclaimer', () => {
    const { container } = render(
      <Boot splash>
        <Pending />
      </Boot>,
    )
    const status = screen.getByRole('status')
    expect(status.textContent).toContain(PRODUCT_NAME)
    expect(status.textContent).toContain('Yuklanmoqda')
    expect(status.textContent).toContain(footer.disclaimer)
    const img = container.querySelector('img')!
    expect(img.getAttribute('src')).toBe(SPLASH_STILL)
    expect(img.getAttribute('alt')).toBe('') // decorative: the status text says what is happening
    expect([img.getAttribute('width'), img.getAttribute('height')]).toEqual(['400', '400']) // no layout shift
  })

  it('plain, stays a blank canvas with an accessible loading state', () => {
    const { container } = render(
      <Boot>
        <Pending />
      </Boot>,
    )
    expect(screen.getByRole('status', { name: 'Yuklanmoqda' })).toBeTruthy()
    expect(container.querySelector('img')).toBeNull()
  })

  it('renders the children once their code is there, with nothing of the splash left', () => {
    const { container } = render(
      <Boot splash>
        <p>ish maydoni</p>
      </Boot>,
    )
    expect(screen.getByText('ish maydoni')).toBeTruthy()
    expect(container.querySelector('img')).toBeNull()
  })
})
