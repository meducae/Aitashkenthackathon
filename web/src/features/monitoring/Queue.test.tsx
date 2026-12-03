// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { DATASETS } from '../uzex/fixtures.test-helpers'
import type { QueueEvent } from './model'
import { Queue } from './Queue'

const dataset = DATASETS[0]

const event = (key: string, over: Partial<QueueEvent> = {}): QueueEvent => ({
  event_key: key,
  dataset_id: dataset.dataset_id,
  entity_id: 'E1',
  entity_label: 'TRIMARD BIZNES МЧЖ',
  product_key: 'lpg~a0f4aa87',
  product_label: 'Suyultirilgan gaz',
  unit_label: null,
  contract_ids: ['424896'],
  start_date: '2026-11-13',
  end_date: '2026-11-17',
  status: 'closed',
  priority_tier: 'medium',
  members: [
    { price_type: 'range_min', price_type_label: 'Minimal narx', episode_key: 'ep-min', cumulative_pct: 0.43, status: 'closed' },
    { price_type: 'range_max', price_type_label: 'Maksimal narx', episode_key: 'ep-max', cumulative_pct: 34.93, status: 'closed' },
  ],
  ...over,
})

function stub(handler: (url: URL) => unknown) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      const body = handler(url)
      const status = body instanceof Error ? 500 : 200
      return new Response(JSON.stringify(body instanceof Error ? { title: 'Xato', status, detail: body.message } : body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}

function Where() {
  return <output data-testid="where">{useLocation().search}</output>
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Queue dataset={dataset} demo={false} scope="all" scopeLabel="Barcha birja shartnomalari" />
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('Monitoring queue', () => {
  it('lists the product’s open events: seller, contract, window, R per price type and priority; a chosen one opens its evidence', async () => {
    const user = userEvent.setup()
    const calls = stub(() => ({ items: [event('k1')], total: 1 }))
    renderAt('/monitoring?product_key=lpg~a0f4aa87')
    const queue = await screen.findByRole('region', { name: 'Tekshiruv navbati' })
    const row = await within(queue).findByRole('button', { name: /TRIMARD BIZNES/ })
    expect(row.textContent).toContain('shartnoma 424896')
    expect(row.textContent).toContain('13.11.2026–17.11.2026')
    expect(row.textContent).toMatch(/Maksimal narx: R \+34,93%/)
    expect(row.textContent).toContain('O‘rta ustuvorlik')
    const asked = calls.find((u) => u.pathname.endsWith('/surveillance/events'))!
    expect(Object.fromEntries(asked.searchParams)).toEqual({ dataset_id: dataset.dataset_id, scope: 'all', status: 'open', product_id: 'lpg', limit: '5' })
    // No evidence action until an event is chosen; then the largest move's episode opens.
    expect(within(queue).queryByRole('link', { name: 'Dalilni ochish' })).toBeNull()
    await user.click(row)
    await waitFor(() => expect(screen.getByTestId('where').textContent).toContain('event=event%3Ak1'))
    const evidence = within(queue).getByRole('link', { name: 'Dalilni ochish' })
    expect(evidence.getAttribute('href')).toContain('/uzex/E1?')
    expect(evidence.getAttribute('href')).toContain('price_type=range_max')
    expect(evidence.getAttribute('href')).toContain('episode=ep-max')
  })

  it('with no open event for the product, says so in one line and lists the scope’s top three, labelled with the scope', async () => {
    const calls = stub((url) =>
      url.searchParams.has('product_id') ? { items: [], total: 0 } : { items: [event('k1'), event('k2', { entity_label: 'INTERNEFT' })], total: 9 },
    )
    renderAt('/monitoring')
    const queue = await screen.findByRole('region', { name: 'Tekshiruv navbati' })
    expect(await within(queue).findByText(/Tanlangan mahsulot bo‘yicha ochiq hodisa yo‘q/)).toBeTruthy()
    expect(within(queue).getByRole('heading', { name: 'Barcha birja shartnomalari bo‘yicha' })).toBeTruthy()
    expect(within(queue).getAllByRole('button')).toHaveLength(2)
    const top = calls.filter((u) => u.pathname.endsWith('/surveillance/events')).at(-1)!
    expect(top.searchParams.has('product_id')).toBe(false)
    expect(top.searchParams.get('limit')).toBe('3')
    // The default product is sugar, the worked example (the open uzex window has no sugar trades).
    expect(calls[0].searchParams.get('product_id')).toBe('sugar')
  })

  it('states a failed request with a retry instead of an empty queue', async () => {
    stub(() => new Error('Snapshot topilmadi'))
    renderAt('/monitoring')
    expect(await screen.findByRole('heading', { name: 'Tekshiruv navbati yuklanmadi' })).toBeTruthy()
  })
})
