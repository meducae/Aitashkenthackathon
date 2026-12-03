// @vitest-environment jsdom
import { act, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { useReducedMotion } from './motion'
import { SlidingValue, Swap } from './motionPrimitives'

afterEach(() => {
  delete document.documentElement.dataset.reducedMotion
})

function Probe() {
  return <span data-testid="reduced">{String(useReducedMotion())}</span>
}

describe('motion primitives', () => {
  it('follows the app setting as well as the OS one', async () => {
    render(<Probe />)
    expect(screen.getByTestId('reduced').textContent).toBe('false')
    await act(async () => {
      document.documentElement.dataset.reducedMotion = 'true'
      await Promise.resolve()
    })
    expect(screen.getByTestId('reduced').textContent).toBe('true')
  })

  it('does not animate the first render and keeps content readable on a swap', () => {
    const { rerender, container } = render(<Swap swapKey="a">Birinchi</Swap>)
    const first = container.firstElementChild as HTMLElement
    // No entrance on the first render: no inline opacity left at 0.
    expect(first.style.opacity === '' || first.style.opacity === '1').toBe(true)
    rerender(<Swap swapKey="a">Birinchi, yangilangan</Swap>)
    // Same key: the same element, updated in place (no replay).
    expect(container.firstElementChild).toBe(first)
    rerender(<Swap swapKey="b">Ikkinchi</Swap>)
    expect(container.firstElementChild).not.toBe(first)
    expect(container.textContent).toBe('Ikkinchi')
  })

  it('renders plain markup under reduced motion', () => {
    document.documentElement.dataset.reducedMotion = 'true'
    const { container, rerender } = render(<Swap swapKey="a">A</Swap>)
    rerender(<Swap swapKey="b">B</Swap>)
    expect((container.firstElementChild as HTMLElement).getAttribute('style')).toBeNull()
    const value = render(<SlidingValue text="12" value={12} />)
    value.rerender(<SlidingValue text="13" value={13} />)
    expect(value.container.textContent).toBe('13')
  })

  it('shows only real values: the current one is read, the leaving one is hidden from assistive technology', () => {
    const { container, rerender } = render(<SlidingValue text="508" value={508} />)
    expect(container.textContent).toBe('508')
    rerender(<SlidingValue text="62" value={62} />)
    const visible = [...container.querySelectorAll('span span')].filter((el) => el.getAttribute('aria-hidden') !== 'true')
    expect(visible.map((el) => el.textContent)).toEqual(['62'])
    // Whatever is still leaving is one of the two real values, never an interpolated figure.
    for (const el of container.querySelectorAll('span span')) expect(['508', '62']).toContain(el.textContent)
  })
})
