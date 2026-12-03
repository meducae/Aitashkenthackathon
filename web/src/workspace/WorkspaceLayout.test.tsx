// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '../design-system/testing/render'
import { footer } from '../content'
import { NAV } from './nav'
import { RAIL_COLLAPSED_KEY, WorkspaceLayout } from './WorkspaceLayout'

const auth = vi.hoisted(() => ({ denied: new Set<string>() }))
vi.mock('../app/auth', () => ({
  useAuth: () => ({
    can: (p: string) => !auth.denied.has(p),
    user: { display_name: 'Web tekshiruv', username: 'webcheck', roles: ['analyst'] },
    signOut: async () => {},
  }),
}))

beforeEach(() => localStorage.clear())
afterEach(() => auth.denied.clear())

function renderAt(path: string) {
  // The simulator routes mount the run's nav context, which reads the API (main.tsx provides the client).
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<WorkspaceLayout />}>
            <Route path="*" element={<p>Sahifa</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const rail = () => screen.getByRole('navigation', { name: 'Ish maydoni bo‘limlari' })

describe('WorkspaceLayout rail', () => {
  it('lays out the workflow groups of the navigation as named lists of its real destinations', () => {
    renderAt('/monitoring')
    const lists = within(rail()).getAllByRole('list')
    expect(lists.map((l) => l.getAttribute('aria-labelledby') && document.getElementById(l.getAttribute('aria-labelledby')!)?.textContent)).toEqual(
      NAV.map((g) => g.label),
    )
    const observe = within(rail()).getByRole('list', { name: 'Kuzatish' })
    expect(within(observe).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/monitoring', '/uzex', '/grafik'])
    // the market data, Fiskal cheklar and Chakana narxlar listed after Mahalliy bozorlar (the user: «yashirin qolmasin»)
    const data = within(rail()).getByRole('list', { name: 'Bozor ma’lumotlari' })
    expect(within(data).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/tovarlar', '/hududlar', '/cheklar', '/chakana'])
    // no destination twice
    const hrefs = within(rail()).getAllByRole('link').map((a) => a.getAttribute('href')).filter((h) => h !== '/')
    expect(new Set(hrefs).size).toBe(hrefs.length)
    expect(within(rail()).getByRole('link', { name: 'Monitoring markazi' }).getAttribute('aria-current')).toBe('page')
    expect(within(rail()).getByRole('link', { name: 'UZEX kuzatuvi' }).getAttribute('aria-current')).toBeNull()
  })

  it('carries the shared disclaimer from content.ts, never its own copy, and the note on signals', () => {
    renderAt('/monitoring')
    const text = screen.getByRole('contentinfo').textContent ?? ''
    expect(text).toContain(footer.disclaimer)
    expect(text).toContain('Statistik signallar huquqiy xulosa emas')
  })

  it('lists only the destinations the user may open', () => {
    auth.denied.add('fiscal.read')
    renderAt('/monitoring')
    expect(within(rail()).queryByRole('link', { name: 'Fiskal cheklar' })).toBeNull()
    expect(within(rail()).getByRole('link', { name: 'Ma’lumot va metodologiya' })).toBeTruthy()
  })

  it('marks a page inside a section as within it, not as the section’s own page', () => {
    renderAt('/uzex/E1')
    const uzex = within(rail()).getByRole('link', { name: 'UZEX kuzatuvi' })
    expect(uzex.getAttribute('aria-current')).toBe('true')
    expect(uzex.hasAttribute('data-current')).toBe(true)
  })

  it('says «Simulyatsiya — kuzatuv emas» in the laboratory group on the simulator, and only there', () => {
    const { unmount } = renderAt('/simulyator/run-1')
    const lab = within(rail()).getByRole('list', { name: 'Modellashtirish' }).closest('[data-simulated]')
    expect(lab).not.toBeNull()
    expect(within(lab as HTMLElement).getByText('Simulyatsiya — kuzatuv emas')).toBeTruthy()
    unmount()
    renderAt('/monitoring')
    expect(screen.queryByText('Simulyatsiya — kuzatuv emas')).toBeNull()
    expect(rail().querySelector('[data-simulated]')).toBeNull()
  })

  it('folds to its icons, keeps the choice and names each destination in a tooltip on keyboard focus', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    const fold = screen.getByRole('button', { name: 'Menyuni yig‘ish' })
    expect(fold.getAttribute('aria-expanded')).toBe('true')
    expect(fold.getAttribute('aria-controls')).toBe('ws-nav')
    await user.click(fold)
    const aside = rail().closest('aside')!
    expect(aside.hasAttribute('data-collapsed')).toBe(true)
    expect(localStorage.getItem(RAIL_COLLAPSED_KEY)).toBe('1')
    const unfold = screen.getByRole('button', { name: 'Menyuni yoyish' })
    expect(unfold.getAttribute('aria-expanded')).toBe('false')
    // Names stay the links' accessible names; on keyboard focus each also shows as a tooltip.
    const target = within(rail()).getByRole('link', { name: 'Monitoring markazi' })
    for (let i = 0; i < 8 && document.activeElement !== target; i++) await user.tab()
    expect(document.activeElement).toBe(target)
    expect((await screen.findByRole('tooltip')).textContent).toContain('Monitoring markazi')
    await user.keyboard('{Escape}')
    await act(async () => {
      await user.click(unfold)
    })
    expect(aside.hasAttribute('data-collapsed')).toBe(false)
    expect(localStorage.getItem(RAIL_COLLAPSED_KEY)).toBe('0')
    await waitFor(() => expect(screen.queryByRole('tooltip')).toBeNull())
  })

  it('still folds when storage is unavailable, for as long as the page is open', async () => {
    const user = userEvent.setup()
    const getItem = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('denied')
    })
    const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('denied')
    })
    try {
      renderAt('/monitoring')
      expect(rail().closest('aside')!.hasAttribute('data-collapsed')).toBe(false)
      await user.click(screen.getByRole('button', { name: 'Menyuni yig‘ish' }))
      expect(rail().closest('aside')!.hasAttribute('data-collapsed')).toBe(true)
    } finally {
      getItem.mockRestore()
      setItem.mockRestore()
    }
  })

  it('keeps focus inside the phone drawer, closes it on Escape and returns focus to the menu button', async () => {
    const user = userEvent.setup()
    renderAt('/uzex')
    const menu = screen.getByRole('button', { name: 'Bo‘limlar' })
    await user.click(menu)
    const drawer = await screen.findByRole('dialog', { name: 'Bo‘limlar' })
    expect(document.activeElement).toBe(within(drawer).getByRole('button', { name: 'Yopish' }))
    // Tab past the last destination wraps inside the drawer; it never reaches the page behind it.
    const links = within(drawer).getAllByRole('link')
    for (let i = 0; i < links.length + 3; i++) {
      await user.tab()
      expect(drawer.contains(document.activeElement)).toBe(true)
    }
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    // React Aria restores focus on the next frame after the drawer unmounts.
    await waitFor(() => expect(document.activeElement).toBe(menu))
  })

  it('closes the phone drawer when a destination is chosen', async () => {
    const user = userEvent.setup()
    renderAt('/uzex')
    await user.click(screen.getByRole('button', { name: 'Bo‘limlar' }))
    const drawer = await screen.findByRole('dialog', { name: 'Bo‘limlar' })
    await user.click(within(drawer).getByRole('link', { name: 'Muhim tovarlar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('opens folded when that was the last choice', () => {
    localStorage.setItem(RAIL_COLLAPSED_KEY, '1')
    renderAt('/monitoring')
    expect(rail().closest('aside')!.hasAttribute('data-collapsed')).toBe(true)
    expect(screen.getByRole('button', { name: 'Menyuni yoyish' })).toBeTruthy()
  })
})
