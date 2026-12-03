// @vitest-environment jsdom
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { TERMINAL_LAYOUT_KEY } from './layoutPrefs'
import { TERMINAL_MODES, isModeAvailable } from './modes'
import { TerminalLayout, type TerminalLayoutProps } from './TerminalLayout'

const auth = vi.hoisted(() => ({ denied: new Set<string>() }))
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => !auth.denied.has(p) }) }))

beforeEach(() => {
  localStorage.clear()
  window.innerWidth = 1440
})
afterEach(() => auth.denied.clear())

const ALL: Omit<TerminalLayoutProps, 'title'> = {
  watch: { title: 'Bozor', content: <p>ro‘yxat</p> },
  canvas: { title: 'Xarita', subject: 'Shakar · 3 oy', content: <p>xarita</p> },
  dock: { title: 'Grafik', content: <p>grafik</p> },
  inspector: { title: 'Dalillar', content: <p>dalil</p> },
}

function renderAt(path: string, props: Partial<TerminalLayoutProps> = ALL) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <TerminalLayout title="Bozor sharhi" canvas={ALL.canvas} {...props} />
    </MemoryRouter>,
  )
}

const terminal = () => document.querySelector('[data-phone-panel]') as HTMLElement
const stored = () => JSON.parse(localStorage.getItem(TERMINAL_LAYOUT_KEY) ?? 'null')

describe('TerminalLayout', () => {
  it('switches between the modes whose pages exist, carrying the terminal state and not this page’s own keys', () => {
    renderAt('/monitoring?product_key=shakar~0a1b2c3d&region=1726&tab=csv')
    const modes = screen.getByRole('navigation', { name: 'Terminal rejimlari' })
    const links = within(modes).getAllByRole('link')
    expect(links.map((a) => a.textContent)).toEqual(['Bozor sharhi', 'Hududlar', 'Grafiklar', 'Issiqlik xaritasi', 'Tekshiruv', 'Qayta ko‘rish', 'Simulyatsiya'])
    expect(within(modes).getByRole('link', { name: 'Bozor sharhi' }).getAttribute('aria-current')).toBe('page')
    expect(within(modes).getByRole('link', { name: 'Hududlar' }).getAttribute('href')).toBe(
      '/hududlar?product_key=shakar%7E0a1b2c3d&region=1726',
    )
  })

  it('leaves out a mode the user may not open', () => {
    auth.denied.add('cases.read')
    renderAt('/monitoring')
    expect(screen.queryByRole('link', { name: 'Tekshiruv' })).toBeNull()
  })

  it('names each panel by its heading and makes the inspector a complementary landmark', () => {
    renderAt('/monitoring')
    expect(screen.getByRole('heading', { level: 1, name: 'Bozor sharhi' })).toBeTruthy()
    for (const name of ['Bozor', 'Xarita', 'Grafik']) expect(screen.getByRole('region', { name })).toBeTruthy()
    expect(screen.getByRole('complementary', { name: 'Dalillar' })).toBeTruthy()
    expect(screen.getByText('Shakar · 3 oy')).toBeTruthy()
  })

  it('folds a side panel to its strip, keeps the choice and removes its splitter', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    const watch = screen.getByRole('region', { name: 'Bozor' })
    const fold = within(watch).getByRole('button', { name: 'Panelni yig‘ish' })
    expect(fold.getAttribute('aria-expanded')).toBe('true')
    await user.click(fold)
    // The content stays mounted (its scroll and selection survive) but is hidden from everyone.
    expect(within(watch).getByText('ro‘yxat').closest('[hidden]')).not.toBeNull()
    expect(within(watch).getByRole('button', { name: 'Panelni ochish' }).getAttribute('aria-expanded')).toBe('false')
    expect(terminal().dataset.watch).toBe('folded')
    await waitFor(() => expect(stored().folded.watch).toBe(true))
    expect(screen.queryByRole('separator', { name: 'Kuzatuv paneli kengligi' })).toBeNull()
  })

  it('resizes panels from the keyboard within their limits and keeps the sizes', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    const watch = screen.getByRole('separator', { name: 'Kuzatuv paneli kengligi' })
    expect(watch.getAttribute('aria-valuenow')).toBe('304')
    act(() => watch.focus())
    await user.keyboard('{ArrowRight}')
    expect(watch.getAttribute('aria-valuenow')).toBe('320')
    await user.keyboard('{End}')
    expect(watch.getAttribute('aria-valuenow')).toBe('480')
    // The inspector grows to the left and the dock grows upwards.
    const inspector = screen.getByRole('separator', { name: 'Inspektor kengligi' })
    act(() => inspector.focus())
    await user.keyboard('{Shift>}{ArrowLeft}{/Shift}')
    expect(inspector.getAttribute('aria-valuenow')).toBe('384')
    const dock = screen.getByRole('separator', { name: 'Pastki panel balandligi' })
    act(() => dock.focus())
    await user.keyboard('{ArrowUp}')
    expect(dock.getAttribute('aria-valuenow')).toBe('256')
    // Written once the change settles, not on every step.
    await waitFor(() => expect(stored()).toMatchObject({ watch: 480, inspector: 384, dock: 256 }))
    expect(terminal().style.getPropertyValue('--terminal-watch')).toBe('480px')
  })

  it('clamps stored sizes from another screen or build instead of trusting them', () => {
    localStorage.setItem(TERMINAL_LAYOUT_KEY, JSON.stringify({ watch: 9999, dock: 'tall', folded: { inspector: 'yes' } }))
    renderAt('/monitoring')
    expect(screen.getByRole('separator', { name: 'Kuzatuv paneli kengligi' }).getAttribute('aria-valuenow')).toBe('480')
    expect(screen.getByRole('separator', { name: 'Pastki panel balandligi' }).getAttribute('aria-valuenow')).toBe('240')
    expect(terminal().dataset.inspector).toBe('open')
  })

  it('fills the window with the canvas until Escape, keeping the page behind still', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    const canvas = screen.getByRole('region', { name: 'Xarita' })
    await user.click(within(canvas).getByRole('button', { name: 'Oyna bo‘ylab ochish' }))
    expect(canvas.hasAttribute('data-maximised')).toBe(true)
    expect(document.documentElement.style.overflow).toBe('hidden')
    expect(within(canvas).getByRole('button', { name: 'Oynani kichraytirish' }).getAttribute('aria-pressed')).toBe('true')
    // An Escape something inside already handled (a menu, a chart) does not close it.
    const handled = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true, bubbles: true })
    handled.preventDefault()
    act(() => {
      document.dispatchEvent(handled)
    })
    expect(canvas.hasAttribute('data-maximised')).toBe(true)
    await user.keyboard('{Escape}')
    expect(canvas.hasAttribute('data-maximised')).toBe(false)
    expect(document.documentElement.style.overflow).toBe('')
  })

  it('keeps a filled dock open: no fold button while it fills the window', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    const dock = screen.getByRole('region', { name: 'Grafik' })
    await user.click(within(dock).getByRole('button', { name: 'Oyna bo‘ylab ochish' }))
    expect(within(dock).queryByRole('button', { name: 'Panelni yig‘ish' })).toBeNull()
  })

  it('keeps a folded panel’s subject and actions in the page (a phone shows them; wider screens hide them in CSS)', () => {
    window.innerWidth = 1280
    renderAt('/monitoring', { ...ALL, inspector: { title: 'Dalillar', subject: 'E-7', actions: <button type="button">Ochish</button>, content: <p>dalil</p> } })
    const inspector = screen.getByRole('complementary', { name: 'Dalillar' })
    expect(inspector.hasAttribute('data-folded')).toBe(true)
    expect(within(inspector).getByText('E-7')).toBeTruthy()
    expect(within(inspector).getByRole('button', { name: 'Ochish' })).toBeTruthy()
  })

  it('never saves the screen’s default fold: the inspector opens again on a wide screen', async () => {
    const user = userEvent.setup()
    window.innerWidth = 1280
    renderAt('/monitoring')
    const watch = screen.getByRole('separator', { name: 'Kuzatuv paneli kengligi' })
    act(() => watch.focus())
    await user.keyboard('{ArrowRight}')
    await waitFor(() => expect(stored()?.watch).toBe(320))
    expect(stored().folded.inspector).toBeNull()
  })

  it('caps side panels to a share of the terminal so the canvas stays dominant', () => {
    const observers: ResizeObserverCallback[] = []
    vi.stubGlobal(
      'ResizeObserver',
      class {
        constructor(cb: ResizeObserverCallback) {
          observers.push(cb)
        }
        observe() {}
        disconnect() {}
      },
    )
    try {
      localStorage.setItem(TERMINAL_LAYOUT_KEY, JSON.stringify({ watch: 480 }))
      renderAt('/monitoring')
      act(() => observers.forEach((cb) => cb([{ contentRect: { width: 1000, height: 700 } } as ResizeObserverEntry], {} as ResizeObserver)))
      const watch = screen.getByRole('separator', { name: 'Kuzatuv paneli kengligi' })
      expect(watch.getAttribute('aria-valuemax')).toBe('260')
      expect(watch.getAttribute('aria-valuenow')).toBe('260')
      expect(terminal().style.getPropertyValue('--terminal-watch')).toBe('260px')
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('ends a drag when the splitter loses the pointer (hidden by a resize mid-drag)', () => {
    renderAt('/monitoring')
    const watch = screen.getByRole('separator', { name: 'Kuzatuv paneli kengligi' })
    fireEvent.pointerDown(watch, { button: 0, pointerId: 1, clientX: 300 })
    expect(terminal().hasAttribute('data-resizing')).toBe(true)
    fireEvent(watch, new Event('lostpointercapture', { bubbles: true }))
    expect(terminal().hasAttribute('data-resizing')).toBe(false)
  })

  it('offers one panel at a time on a phone, the canvas first', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    const choose = screen.getByRole('radiogroup', { name: 'Ko‘rsatiladigan panel' })
    expect(within(choose).getAllByRole('radio').map((r) => r.closest('label')?.textContent ?? r.getAttribute('aria-label'))).toHaveLength(4)
    expect(terminal().dataset.phonePanel).toBe('canvas')
    await user.click(within(choose).getByRole('radio', { name: 'Dalillar' }))
    expect(terminal().dataset.phonePanel).toBe('inspector')
  })

  it('starts with the inspector folded under 1440 px, until the analyst opens it', () => {
    window.innerWidth = 1280
    renderAt('/monitoring')
    expect(terminal().dataset.inspector).toBe('folded')
    expect(within(screen.getByRole('complementary', { name: 'Dalillar' })).getByRole('button', { name: 'Inspektorni ochish' })).toBeTruthy()
  })

  it('gives a missing panel no space and no controls', () => {
    renderAt('/monitoring', { watch: undefined, dock: undefined, inspector: undefined })
    expect(screen.queryByRole('separator')).toBeNull()
    expect(screen.queryByRole('radiogroup', { name: 'Ko‘rsatiladigan panel' })).toBeNull()
    expect(terminal().dataset.watch).toBeUndefined()
    expect(terminal().dataset.dock).toBeUndefined()
  })
})

describe('terminal modes', () => {
  it('gates the replay on signals.read, the permission its endpoint needs', () => {
    expect(TERMINAL_MODES.find((m) => m.id === 'replay')?.permission).toBe('signals.read')
  })

  it('offers a mode only once its route is registered (ready in production, listed in development)', () => {
    const charts = TERMINAL_MODES.find((m) => m.id === 'charts')!
    expect(isModeAvailable(charts, {}, true)).toBe(false)
    expect(isModeAvailable(charts, { '/grafik': false }, false)).toBe(false)
    expect(isModeAvailable(charts, { '/grafik': false }, true)).toBe(true)
    expect(isModeAvailable(charts, { '/grafik': true }, false)).toBe(true)
  })
})

describe('TerminalLayout mode switch on a phone', () => {
  it('wraps the modes instead of a sideways strip that cuts a label', async () => {
    const { readFileSync } = await import('node:fs')
    // By path from the web root (vitest's working directory): jsdom gives import.meta.url no file scheme.
    const css = readFileSync('src/workspace/terminal/TerminalLayout.module.css', 'utf8')
    expect(css).toMatch(/@media \(max-width: 767\.98px\) \{\s*\.modes \{\s*overflow-x: visible;\s*\}\s*\.modes ul \{\s*flex-wrap: wrap;/)
  })
})
