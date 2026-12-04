// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Link, MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '../design-system/testing/render'
import { footer } from '../content'
import { NAV } from './nav'
import { TopbarPortal } from './TopbarPortal'
import { NAV_GROUPS_KEY, SIDEBAR_KEY } from './useSidebarPrefs'
import { RAIL_COLLAPSED_KEY, WorkspaceLayout } from './WorkspaceLayout'

// jsdom has no PointerEvent: a MouseEvent with a pointer id is enough for the resize edge.
if (typeof window.PointerEvent === 'undefined') {
  class PointerEventStub extends MouseEvent {
    pointerId: number
    constructor(type: string, init: PointerEventInit = {}) {
      super(type, init)
      this.pointerId = init.pointerId ?? 1
    }
  }
  ;(window as unknown as { PointerEvent: typeof PointerEventStub }).PointerEvent = PointerEventStub
}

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

  it('opens folded when that was the last choice', () => {
    localStorage.setItem(RAIL_COLLAPSED_KEY, '1')
    renderAt('/monitoring')
    expect(rail().closest('aside')!.hasAttribute('data-collapsed')).toBe(true)
    expect(screen.getByRole('button', { name: 'Menyuni yoyish' })).toBeTruthy()
  })
})

describe('WorkspaceLayout floating sidebar (directive 15 §7)', () => {
  const viewport = window.innerWidth
  beforeEach(() => Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1440 }))
  afterEach(() => Object.defineProperty(window, 'innerWidth', { configurable: true, value: viewport }))
  const handle = () => screen.getByRole('separator', { name: 'Menyu kengligi' })
  const stored = () => JSON.parse(localStorage.getItem(SIDEBAR_KEY) ?? 'null') as { width: number; collapsed: boolean } | null
  const shellWidth = () => (rail().closest('aside')!.parentElement as HTMLElement).style.getPropertyValue('--ws-sidebar-w')

  it('resizes with the keyboard within its limits and keeps the width', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    expect(handle().getAttribute('aria-valuenow')).toBe('240')
    handle().focus()
    await user.keyboard('{ArrowRight}')
    expect(handle().getAttribute('aria-valuenow')).toBe('248')
    await user.keyboard('{Shift>}{ArrowRight}{/Shift}')
    expect(handle().getAttribute('aria-valuenow')).toBe('280')
    await user.keyboard('{End}')
    expect(handle().getAttribute('aria-valuenow')).toBe('320')
    await user.keyboard('{Home}')
    expect(handle().getAttribute('aria-valuenow')).toBe('220')
    expect(stored()).toEqual({ width: 220, collapsed: false })
    expect(shellWidth()).toBe('220px')
  })

  it('follows a drag at once, keeps the width on release, and a double-click restores the default', () => {
    renderAt('/monitoring')
    fireEvent.pointerDown(handle(), { button: 0, clientX: 240, pointerId: 1 })
    fireEvent.pointerMove(handle(), { clientX: 300, pointerId: 1 })
    expect(shellWidth()).toBe('300px')
    expect(stored()).toBeNull() // nothing is kept while dragging
    fireEvent.pointerUp(handle(), { clientX: 300, pointerId: 1 })
    expect(stored()).toEqual({ width: 300, collapsed: false })
    fireEvent.pointerDown(handle(), { button: 0, clientX: 300, pointerId: 2 })
    fireEvent.pointerMove(handle(), { clientX: 900, pointerId: 2 })
    fireEvent.pointerUp(handle(), { clientX: 900, pointerId: 2 })
    expect(stored()?.width).toBe(320) // never wider than its limit
    fireEvent.doubleClick(handle())
    expect(stored()?.width).toBe(240)
  })

  it('clamps a stored width to its limits and restores it after unfolding', async () => {
    const user = userEvent.setup()
    localStorage.setItem(SIDEBAR_KEY, JSON.stringify({ width: 400, collapsed: false }))
    renderAt('/monitoring')
    expect(handle().getAttribute('aria-valuenow')).toBe('320')
    await user.click(screen.getByRole('button', { name: 'Menyuni yig‘ish' }))
    expect(screen.queryByRole('separator')).toBeNull()
    expect(localStorage.getItem(RAIL_COLLAPSED_KEY)).toBe('1')
    await act(async () => {
      await user.click(screen.getByRole('button', { name: 'Menyuni yoyish' }))
    })
    expect(handle().getAttribute('aria-valuenow')).toBe('320')
    await user.click(screen.getByRole('button', { name: 'Standart kenglik' }))
    expect(handle().getAttribute('aria-valuenow')).toBe('240')
  })

  it('keeps the icon rail on a tablet, with no resize edge', () => {
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: query.includes('max-width: 1279px'),
      media: query,
      addEventListener() {},
      removeEventListener() {},
    }))
    try {
      renderAt('/monitoring')
      expect(rail().closest('aside')!.hasAttribute('data-collapsed')).toBe(true)
      expect(screen.queryByRole('separator')).toBeNull()
    } finally {
      vi.unstubAllGlobals()
    }
  })
})

describe('WorkspaceLayout phone navigation (directive 15 §9)', () => {
  beforeEach(() =>
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: query.includes('max-width: 767px'),
      media: query,
      addEventListener() {},
      removeEventListener() {},
    })),
  )
  afterEach(() => vi.unstubAllGlobals())
  const bar = () => screen.getByRole('navigation', { name: 'Asosiy bo‘limlar' })

  it('floats Monitoring, Narxlar, Tekshiruv, AI and «Ko‘proq» at the bottom, marking the current one', () => {
    renderAt('/grafik')
    expect(within(bar()).getAllByRole('link').map((a) => [a.textContent, a.getAttribute('href')])).toEqual([
      ['Monitoring', '/monitoring'],
      ['Narxlar', '/grafik'],
      ['Tekshiruv', '/tekshiruvlar'],
      ['AI', '/ai-analyst'],
    ])
    expect(within(bar()).getByRole('link', { name: 'Narxlar' }).getAttribute('aria-current')).toBe('page')
    expect(within(bar()).getByRole('button', { name: 'Ko‘proq' }).hasAttribute('data-current')).toBe(false)
  })

  it('opens «Ko‘proq» as a sheet of the other sections, keeps focus in it, closes on Escape and returns focus', async () => {
    const user = userEvent.setup()
    renderAt('/uzex/E1')
    const more = within(bar()).getByRole('button', { name: 'Ko‘proq' })
    expect(more.hasAttribute('data-current')).toBe(true) // the current page lives in the sheet
    await user.click(more)
    const sheet = await screen.findByRole('dialog', { name: 'Ko‘proq bo‘limlar' })
    expect(document.activeElement).toBe(within(sheet).getByRole('button', { name: 'Yopish' }))
    const links = within(sheet).getAllByRole('link').map((a) => a.textContent)
    expect(links).toContain('UZEX kuzatuvi')
    expect(links).toContain('Ma’lumot va metodologiya')
    expect(links).not.toContain('Monitoring markazi') // on the bar already
    expect(within(sheet).getByRole('link', { name: 'UZEX kuzatuvi' }).getAttribute('aria-current')).toBe('true')
    for (let i = 0; i < links.length + 3; i++) {
      await user.tab()
      expect(sheet.contains(document.activeElement)).toBe(true)
    }
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await waitFor(() => expect(document.activeElement).toBe(more))
  })

  it('closes the sheet when a section is chosen', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    await user.click(within(bar()).getByRole('button', { name: 'Ko‘proq' }))
    const sheet = await screen.findByRole('dialog', { name: 'Ko‘proq bo‘limlar' })
    await user.click(within(sheet).getByRole('link', { name: 'Muhim tovarlar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })
})

describe('WorkspaceLayout top-bar slot (F2e)', () => {
  function renderPage(page: React.ReactNode) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    return render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/monitoring']}>
          <Routes>
            <Route element={<WorkspaceLayout />}>
              <Route path="*" element={page} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )
  }

  it('puts a page’s content into the top bar, before the account menu, and not into the page', async () => {
    renderPage(
      <>
        <TopbarPortal>
          <span>Bozor tikeri</span>
        </TopbarPortal>
        <p>Sahifa</p>
      </>,
    )
    const banner = screen.getByRole('banner')
    const ticker = await within(banner).findByText('Bozor tikeri')
    expect(screen.getByRole('main').contains(ticker)).toBe(false)
    const account = within(banner).getByRole('button', { name: /Web tekshiruv/ })
    expect(ticker.compareDocumentPosition(account) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('leaves the top bar empty when no page fills it, and renders nothing outside the shell', () => {
    renderPage(<p>Sahifa</p>)
    expect(screen.queryByText('Bozor tikeri')).toBeNull()
    const outside = render(
      <TopbarPortal>
        <span>Tashqarida</span>
      </TopbarPortal>,
    )
    expect(outside.container.textContent).toBe('')
    expect(screen.queryByText('Tashqarida')).toBeNull()
  })
})

describe('WorkspaceLayout collapsible groups (F2e)', () => {
  const groupButton = (name: string) => within(rail()).getByRole('button', { name })
  const stored = () => JSON.parse(localStorage.getItem(NAV_GROUPS_KEY) ?? '[]') as string[]

  it('folds and unfolds a group from its name, by pointer or keyboard, and remembers the choice', async () => {
    const user = userEvent.setup()
    renderAt('/monitoring')
    const button = groupButton('Tekshiruv')
    expect(button.getAttribute('aria-expanded')).toBe('true')
    const body = document.getElementById(button.getAttribute('aria-controls')!)!
    expect(within(body).getByRole('list', { name: 'Tekshiruv' })).toBeTruthy()
    await user.click(button)
    expect(button.getAttribute('aria-expanded')).toBe('false')
    expect(within(rail()).queryByRole('list', { name: 'Tekshiruv' })).toBeNull()
    expect(within(rail()).queryByRole('link', { name: 'Tekshiruvlar' })).toBeNull()
    expect(stored()).toEqual(['Tekshiruv'])
    button.focus()
    await user.keyboard('{Enter}')
    expect(button.getAttribute('aria-expanded')).toBe('true')
    expect(within(rail()).getByRole('link', { name: 'Tekshiruvlar' })).toBeTruthy()
    expect(stored()).toEqual([])
  })

  it('opens with the groups folded last time, except the one holding the current page', () => {
    localStorage.setItem(NAV_GROUPS_KEY, JSON.stringify(['Kuzatish', 'Tizim']))
    renderAt('/uzex/E1')
    expect(groupButton('Kuzatish').getAttribute('aria-expanded')).toBe('true')
    expect(within(rail()).getByRole('link', { name: 'UZEX kuzatuvi' }).getAttribute('aria-current')).toBe('true')
    expect(groupButton('Tizim').getAttribute('aria-expanded')).toBe('false')
  })

  it('opens a folded group when the user navigates into it', async () => {
    const user = userEvent.setup()
    localStorage.setItem(NAV_GROUPS_KEY, JSON.stringify(['Tekshiruv']))
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/monitoring']}>
          <Routes>
            <Route element={<WorkspaceLayout />}>
              <Route path="*" element={<Link to="/tekshiruvlar">Navbatga o‘tish</Link>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )
    expect(groupButton('Tekshiruv').getAttribute('aria-expanded')).toBe('false')
    await user.click(screen.getByRole('link', { name: 'Navbatga o‘tish' }))
    expect(groupButton('Tekshiruv').getAttribute('aria-expanded')).toBe('true')
    expect(within(rail()).getByRole('link', { name: 'Tekshiruvlar' }).getAttribute('aria-current')).toBe('page')
  })

  it('keeps every destination on the folded rail, which has no group buttons', () => {
    localStorage.setItem(SIDEBAR_KEY, JSON.stringify({ width: 240, collapsed: true }))
    localStorage.setItem(NAV_GROUPS_KEY, JSON.stringify(['Tizim']))
    renderAt('/monitoring')
    expect(within(rail()).queryByRole('button', { name: 'Tizim' })).toBeNull()
    expect(within(rail()).getByRole('list', { name: 'Tizim' })).toBeTruthy()
  })
})

