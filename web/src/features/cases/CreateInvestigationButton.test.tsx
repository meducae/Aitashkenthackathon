// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { ToastProvider } from '../../design-system/components'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { DETAIL, ME, problem, stubApi } from './fixtures.test-helpers'
import { CreateInvestigationButton } from './index'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ user: ME, can: (p: string) => permissions.has(p) }) }))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  permissions.add('cases.create')
})
afterEach(() => vi.unstubAllGlobals())

const SIGNALS = [{ id: 's-1', title: 'Shakar narxi 12 kunda 18% oshdi' }]

function Location() {
  const l = useLocation()
  return <output data-testid="location">{l.pathname}</output>
}

function renderButton() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={['/uzex']}>
          <Routes>
            <Route path="/uzex" element={<CreateInvestigationButton signals={SIGNALS} />} />
            <Route path="/tekshiruvlar/:caseId" element={<p>case page</p>} />
          </Routes>
          <Location />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('CreateInvestigationButton', () => {
  it('is not shown without cases.create', () => {
    permissions.clear()
    stubApi({})
    renderButton()
    expect(screen.queryByRole('button', { name: 'Tekshiruv ochish' })).toBeNull()
  })

  it('opens a case from a signal, prefilled with its title, and goes to the case', async () => {
    const calls = stubApi({ 'POST /api/v1/cases': { status: 201, body: DETAIL } })
    renderButton()
    fireEvent.click(screen.getByRole('button', { name: 'Tekshiruv ochish' }))
    const dialog = await screen.findByRole('dialog')
    expect(((within(dialog).getByRole('textbox', { name: /Nomi/ })) as HTMLInputElement).value).toBe(SIGNALS[0].title)
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Nima tekshiriladi/ }), { target: { value: 'Sabab.' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Ochish' }))
    await waitFor(() => expect((screen.getByTestId('location')).textContent).toContain('/tekshiruvlar/c-1'))
    expect(calls[0].body).toMatchObject({ signal_ids: ['s-1'], title: SIGNALS[0].title })
  })

  it('shows why the server refused, e.g. a signal already in an open case', async () => {
    stubApi({ 'POST /api/v1/cases': problem(409, 'signal_in_open_case', 'Signal allaqachon ochiq tekshiruvda: TK-2026-0001.') })
    renderButton()
    fireEvent.click(screen.getByRole('button', { name: 'Tekshiruv ochish' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Nima tekshiriladi/ }), { target: { value: 'Sabab.' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Ochish' }))
    expect(await within(dialog).findByText(/TK-2026-0001/)).toBeTruthy()
    expect((screen.getByTestId('location')).textContent).toContain('/uzex')
  })
})
