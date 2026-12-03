// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DateStrip } from './DateStrip'
import { revealScrollLeft } from './stripScroll'

// The nine observed weeks of narxstat_weekly (30.09–25.11.2026), by their ISO week start.
const WEEKS = [
  '2026-09-28',
  '2026-10-05',
  '2026-10-12',
  '2026-10-19',
  '2026-10-26',
  '2026-11-02',
  '2026-11-09',
  '2026-11-16',
  '2026-11-23',
]

describe('revealScrollLeft', () => {
  it('keeps the scroll when the stop is already in view', () => {
    expect(revealScrollLeft(100, 300, 200, 90)).toBe(100)
  })
  it('moves left to the stop when it starts before the view', () => {
    expect(revealScrollLeft(500, 300, 200, 90)).toBe(200)
  })
  it('moves right just enough to show the stop whole', () => {
    expect(revealScrollLeft(0, 300, 800, 90)).toBe(590)
  })
  it('shows a stop wider than the track from its start', () => {
    expect(revealScrollLeft(0, 50, 800, 90)).toBe(800)
  })
})

describe('DateStrip', () => {
  // jsdom has no layout: stops are 90 px wide every 100 px, and the track shows 300 px (three stops).
  const scroll = new WeakMap<Element, number>()
  const stopIndex = (el: HTMLElement) =>
    el.getAttribute('role') === 'radio'
      ? Array.from(el.closest('[role="radiogroup"]')?.querySelectorAll('[role="radio"]') ?? []).indexOf(el)
      : -1
  const geometry: Record<string, PropertyDescriptor> = {
    offsetLeft: {
      get(this: HTMLElement) {
        return Math.max(0, stopIndex(this)) * 100
      },
    },
    offsetWidth: {
      get(this: HTMLElement) {
        return stopIndex(this) >= 0 ? 90 : 0
      },
    },
    clientWidth: {
      get(this: HTMLElement) {
        return this.getAttribute('role') === 'radiogroup' ? 300 : 0
      },
    },
    scrollLeft: {
      get(this: HTMLElement) {
        return scroll.get(this) ?? 0
      },
      set(this: HTMLElement, value: number) {
        scroll.set(this, value)
      },
    },
  }
  const originals = new Map<string, PropertyDescriptor | undefined>()

  beforeEach(() => {
    for (const [name, descriptor] of Object.entries(geometry)) {
      originals.set(name, Object.getOwnPropertyDescriptor(HTMLElement.prototype, name))
      Object.defineProperty(HTMLElement.prototype, name, { configurable: true, ...descriptor })
    }
  })
  afterEach(() => {
    cleanup()
    for (const [name, original] of originals) {
      if (original) Object.defineProperty(HTMLElement.prototype, name, original)
      else Reflect.deleteProperty(HTMLElement.prototype, name)
    }
    originals.clear()
  })

  const strip = (selected: string | null) => (
    <DateStrip periods={WEEKS} sourceDates={new Map()} selected={selected} freq="week" onSelect={vi.fn()} />
  )

  it('scrolls the track, not the page, so the checked newest week is in view on load', () => {
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    render(strip('2026-11-23'))
    expect(screen.getByRole('radiogroup', { name: 'Kuzatuv sanasi' }).scrollLeft).toBe(590)
    expect(scrollTo).not.toHaveBeenCalled()
    scrollTo.mockRestore()
  })

  it('shows the newest week, the tab stop, when none is checked', () => {
    render(strip(null))
    expect(screen.getByRole('radiogroup').scrollLeft).toBe(590)
  })

  it('follows the checked week when it changes, and leaves a week already in view alone', () => {
    const { rerender } = render(strip('2026-11-23'))
    const track = screen.getByRole('radiogroup')
    rerender(strip('2026-09-28'))
    expect(track.scrollLeft).toBe(0)
    rerender(strip('2026-10-05'))
    expect(track.scrollLeft).toBe(0)
  })
})
