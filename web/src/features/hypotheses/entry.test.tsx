// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { configure, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { HypothesisEntry, type HypothesisEntryProps } from './entry'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))
configure({ asyncUtilTimeout: 5000 })

beforeEach(() => permissions.clear())
afterEach(() => vi.unstubAllGlobals())

const SCOPE = { title: 'S-001 · test mahsulot narxi', summary: 'Signal bo‘yicha tekshiruv', dataset_id: 'test_dataset', product_key: 'test~product', period_start: '2026-11-03', period_end: '2026-11-04' }

function stub(cases: { id: string; status: string }[], created = { id: 'new-case', status: 'open' }) {
  const calls: { url: URL; init?: RequestInit }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const url = new URL(input, 'http://localhost')
      calls.push({ url, init })
      const body = init?.method === 'POST' ? created : { items: cases, total: cases.length, limit: 5, offset: 0 }
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

function renderEntry(props: HypothesisEntryProps) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/uzex']}>
        <Routes>
          <Route path="/uzex" element={<HypothesisEntry {...props} />} />
          <Route path="/tekshiruvlar/:caseId/gipotezalar" element={<p>workspace</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('HypothesisEntry', () => {
  it('links a case to its workspace, only for users who can read cases', () => {
    permissions.add('cases.read')
    renderEntry({ caseId: 'c 1' })
    expect(screen.getByRole('link', { name: 'Gipotezalar' }).getAttribute('href')).toBe('/tekshiruvlar/c%201/gipotezalar')
  })

  it('shows nothing without case access', () => {
    const { container } = renderEntry({ caseId: 'c1' })
    expect(container.textContent).toBe('')
  })

  it('opens the open case a signal is linked to, ignoring closed ones', async () => {
    permissions.add('cases.read')
    permissions.add('cases.create')
    const calls = stub([
      { id: 'closed', status: 'closed_no_action' },
      { id: 'live', status: 'in_review' },
    ])
    renderEntry({ signal: { id: 'sig-1', key: 'sk-1' }, scope: SCOPE })
    const link = await screen.findByRole('link', { name: 'Gipotezalar' })
    expect(link.getAttribute('href')).toBe('/tekshiruvlar/live/gipotezalar')
    expect(calls[0].url.searchParams.get('signal_key')).toBe('sk-1')
    expect(screen.queryByRole('button', { name: 'Tekshiruv ochish' })).toBeNull()
  })

  it('offers a new case for a signal without an open case, and creates it only after confirmation', async () => {
    permissions.add('cases.read')
    permissions.add('cases.create')
    const calls = stub([{ id: 'closed', status: 'closed_referred' }])
    renderEntry({ signal: { id: 'sig-1', key: 'sk-1' }, scope: SCOPE })
    fireEvent.click(await screen.findByRole('button', { name: 'Tekshiruv ochish' }))
    expect(calls.some((c) => c.init?.method === 'POST')).toBe(false)
    const dialog = await screen.findByRole('alertdialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tekshiruv ochish' }))
    expect(await screen.findByText('workspace')).toBeTruthy()
    const post = calls.find((c) => c.init?.method === 'POST')
    expect(JSON.parse(String(post?.init?.body))).toEqual({ ...SCOPE, signal_ids: ['sig-1'] })
  })

  it('uses the host’s batched lookup instead of its own request', async () => {
    permissions.add('cases.read')
    permissions.add('cases.create')
    const calls = stub([])
    const { unmount } = renderEntry({ signal: { id: 'sig-1', key: 'sk-1' }, scope: SCOPE, existingCase: { id: 'known' } })
    expect(screen.getByRole('link', { name: 'Gipotezalar' }).getAttribute('href')).toBe('/tekshiruvlar/known/gipotezalar')
    unmount()
    renderEntry({ signal: { id: 'sig-1', key: 'sk-1' }, scope: SCOPE, existingCase: null })
    expect(screen.getByRole('button', { name: 'Tekshiruv ochish' })).toBeTruthy()
    await waitFor(() => expect(calls).toHaveLength(0))
  })

  it('fixes the case to the scope’s data class', async () => {
    permissions.add('cases.create')
    const calls = stub([])
    renderEntry({ scope: { ...SCOPE, data_class: 'synthetic_evaluation' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Tekshiruv ochish' }))
    fireEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Tekshiruv ochish' }))
    expect(await screen.findByText('workspace')).toBeTruthy()
    expect(JSON.parse(String(calls.find((c) => c.init?.method === 'POST')?.init?.body))).toMatchObject({ data_class: 'synthetic_evaluation', signal_ids: [] })
  })

  it('sends a district case’s entities and market id, and never a malformed market id', async () => {
    permissions.add('cases.create')
    const calls = stub([])
    const district = { ...SCOPE, entity_ids: ['narxstat:1726290'], market_id: 'district:toshkent_shahri:1726290' }
    const { unmount } = renderEntry({ scope: district })
    fireEvent.click(await screen.findByRole('button', { name: 'Tekshiruv ochish' }))
    fireEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Tekshiruv ochish' }))
    expect(await screen.findByText('workspace')).toBeTruthy()
    expect(JSON.parse(String(calls.find((c) => c.init?.method === 'POST')?.init?.body))).toMatchObject({ entity_ids: ['narxstat:1726290'], market_id: 'district:toshkent_shahri:1726290' })
    unmount()
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    const { container } = renderEntry({ scope: { ...district, market_id: 'toshkent-shahri.yashnobod' } })
    expect(container.textContent).toBe('')
    expect(error).toHaveBeenCalled()
    error.mockRestore()
  })

  it('opens a case from a scope without any signal lookup', async () => {
    permissions.add('cases.create')
    const calls = stub([])
    renderEntry({ scope: SCOPE })
    expect(await screen.findByRole('button', { name: 'Tekshiruv ochish' })).toBeTruthy()
    await waitFor(() => expect(calls).toHaveLength(0))
  })

  it('offers nothing to users who can neither read nor create cases', async () => {
    const calls = stub([])
    const { container } = renderEntry({ signal: { id: 'sig-1', key: 'sk-1' }, scope: SCOPE })
    await waitFor(() => expect(calls).toHaveLength(0))
    expect(container.textContent).toBe('')
  })
})
