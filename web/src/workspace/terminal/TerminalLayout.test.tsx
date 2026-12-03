// @vitest-environment jsdom
import { act, render, screen, within } from '@testing-library/react'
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
    expect(links.map((a) => a.textContent)).toEqual(['Bozor sharhi', 'Hududlar', 'Tekshiruv', 'Simulyatsiya'])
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
    expect(stored().folded.watch).toBe(true)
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
    expect(stored()).toMatchObject({ watch: 480, inspector: 384, dock: 256 })
    expect(terminal().style.getPropertyValue('--terminal-watch')).toBe('480px')
  })

  it('clamps stored sizes from another screen or build instead of trusting them', () => {
    localStorage.setItem(TERMINAL_LAYOUT_KEY, JSON.stringify({ watch: 9999, dock: 'tall', folded: { inspector: 'yes' } }))
    renderAt('/monitoring')
    expect(screen.getByRole('separator', { name: 'Kuzatuv paneli kengligi' }).getAttribute('aria-valuenow')).toBe('480')
    expect(screen.getByRole('separator', { name: 'Pastki panel balandligi' }).getAttribute('aria-valuenow')).toBe('240')
    expect(terminal().dataset.inspector).toBe('open')
  })

  it('fills the window with the canvas where the browser has no fullscreen, until Escape', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    const canvas = screen.getByRole('region', { name: 'Xarita' })
    await user.click(within(canvas).getByRole('button', { name: 'To‘liq ekran' }))
    expect(canvas.hasAttribute('data-maximised')).toBe(true)
    expect(within(canvas).getByRole('button', { name: 'To‘liq ekrandan chiqish' })).toBeTruthy()
    await user.keyboard('{Escape}')
    expect(canvas.hasAttribute('data-maximised')).toBe(false)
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
  it('offers a mode only once its route is registered (ready in production, listed in development)', () => {
    const charts = TERMINAL_MODES.find((m) => m.id === 'charts')!
    expect(isModeAvailable(charts, {}, true)).toBe(false)
    expect(isModeAvailable(charts, { '/grafik': false }, false)).toBe(false)
    expect(isModeAvailable(charts, { '/grafik': false }, true)).toBe(true)
    expect(isModeAvailable(charts, { '/grafik': true }, false)).toBe(true)
  })
})
