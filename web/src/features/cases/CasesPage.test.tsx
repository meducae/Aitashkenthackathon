// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { ToastProvider } from '../../design-system/components'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import CasesPage from './CasesPage'
import { DETAIL, ME, SUMMARY, problem, stubApi } from './fixtures.test-helpers'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ user: ME, can: (p: string) => permissions.has(p) }) }))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  permissions.add('cases.read')
})
afterEach(() => vi.unstubAllGlobals())

const PAGE = { items: [SUMMARY], total: 1, limit: 25, offset: 0 }

function Location() {
  const l = useLocation()
  return <output data-testid="location">{l.pathname + l.search}</output>
}

function renderPage(path = '/tekshiruvlar') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/tekshiruvlar" element={<CasesPage />} />
            <Route path="/tekshiruvlar/:caseId" element={<p>case page</p>} />
          </Routes>
          <Location />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('CasesPage', () => {
  it('lists active cases by default with priority, status and the lead', async () => {
    const calls = stubApi({ '/api/v1/cases': { body: PAGE } })
    renderPage()
    const row = (await screen.findByRole('link', { name: 'TK-2026-0001' })).closest('tr')!
    expect(within(row).getByText('Yuqori')).toBeTruthy()
    expect(within(row).getByText('Ko‘rib chiqilmoqda')).toBeTruthy()
    expect(within(row).getByText(ME.display_name)).toBeTruthy()
    expect((screen.getByRole('link', { name: 'TK-2026-0001' })).getAttribute('href')).toBe( '/tekshiruvlar/c-1')
    expect(calls[0].url.searchParams.getAll('status')).toEqual(['open', 'in_review', 'awaiting_evidence', 'escalated'])
  })

  it('marks a demo case with the sample badge, and an ordinary one without', async () => {
    const demo = { ...SUMMARY, id: 'c-2', number: 'TK-2026-0002', title: 'Namuna: shakar', demo: true }
    stubApi({ '/api/v1/cases': { body: { ...PAGE, items: [SUMMARY, demo], total: 2 } } })
    renderPage()
    const row = (n: string) => screen.getByRole('link', { name: n }).closest('tr')!
    await screen.findByRole('link', { name: 'TK-2026-0002' })
    expect(within(row('TK-2026-0002')).getByText('Namuna maʼlumot')).toBeTruthy()
    expect(within(row('TK-2026-0002')).getByText(/haqiqiy bozor maʼlumoti emas/)).toBeTruthy()
    expect(within(row('TK-2026-0001')).queryByText('Namuna maʼlumot')).toBeNull()
  })

  it('filters by priority through the URL and asks the server', async () => {
    const calls = stubApi({ '/api/v1/cases': { body: PAGE } })
    renderPage()
    await screen.findByRole('link', { name: 'TK-2026-0001' })
    fireEvent.click(within(screen.getByRole('radiogroup', { name: 'Ustuvorlik' })).getByRole('radio', { name: 'Yuqori' }))
    await waitFor(() => expect((screen.getByTestId('location')).textContent).toContain('/tekshiruvlar?priority=high'))
    await waitFor(() => expect(calls.at(-1)!.url.searchParams.get('priority')).toBe('high'))
  })

  it('shows an empty queue, and the create button only with cases.create', async () => {
    stubApi({ '/api/v1/cases': { body: { items: [], total: 0, limit: 25, offset: 0 } } })
    renderPage()
    expect(await screen.findByText('Tekshiruv topilmadi')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Tekshiruv ochish' })).toBeNull()
  })

  it('opens a case by hand and goes to it', async () => {
    permissions.add('cases.create')
    const calls = stubApi({
      '/api/v1/cases': { body: PAGE },
      'POST /api/v1/cases': { status: 201, body: { ...DETAIL, signals: [] } },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Tekshiruv ochish' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Nomi/ }), { target: { value: 'Qo‘lda tekshiruv' } })
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Nima tekshiriladi/ }), { target: { value: 'Sabab.' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Ochish' }))
    await waitFor(() => expect((screen.getByTestId('location')).textContent).toContain('/tekshiruvlar/c-1'))
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({
      title: 'Qo‘lda tekshiruv',
      summary: 'Sabab.',
      priority: 'medium',
      signal_ids: [],
    })
  })

  it('explains a missing permission', async () => {
    stubApi({ '/api/v1/cases': problem(403, 'forbidden', 'Ruxsat yo‘q.') })
    renderPage()
    expect(await screen.findByText('Tekshiruvlar: ruxsat yo‘q')).toBeTruthy()
  })
})
