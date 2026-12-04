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

const granted = vi.hoisted(() => new Set<string>(['signals.read']))
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => granted.has(p) }) }))

// Mezon draws with WebGL; here its contract is what matters: its state, and the one evidence button it renders.
vi.mock('../mezon', () => ({
  Mezon: ({ state, onOpenEvidence }: { state: string; onOpenEvidence?: () => void }) => (
    <div data-testid="mezon" data-state={state}>
      {onOpenEvidence && (
        <button type="button" onClick={onOpenEvidence}>
          Dalilni ochish
        </button>
      )}
    </div>
  ),
}))

const dataset = DATASETS[0]

const event = (key: string, over: Partial<QueueEvent> = {}): QueueEvent => ({
  event_key: key,
  dataset_id: dataset.dataset_id,
  entity_id: 'E1',
  entity_label: 'TRIMARD BIZNES МЧЖ',
  product_key: 'lpg~a0f4aa87',
  product_label: 'Suyultirilgan gaz · shartnoma 424896',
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

function stub(handler: (url: URL) => unknown | Promise<unknown>) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      const body = await handler(url)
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
  const { pathname, search } = useLocation()
  return <output data-testid="where">{pathname + search}</output>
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
    let release!: () => void
    const held = new Promise<void>((resolve) => {
      release = resolve
    })
    const calls = stub((url) => (url.pathname.includes('/uzex/enterprises/') ? held.then(() => ({ points: [{}] })) : { items: [event('k1')], total: 1 }))
    renderAt('/monitoring?product_key=lpg~a0f4aa87')
    const queue = await screen.findByRole('region', { name: 'Tekshiruv navbati' })
    const row = await within(queue).findByRole('button', { name: /TRIMARD BIZNES/ })
    expect(row.textContent).toContain('shartnoma 424896')
    // A contract the label already names is not repeated.
    expect(row.textContent?.match(/424896/g)).toHaveLength(1)
    expect(row.textContent).toContain('13.11.2026–17.11.2026')
    // The change as badges per price type («maks +34,93%», «min +0,43%»), and the period as a chip.
    expect(row.textContent).toMatch(/maks\+34,93%/)
    expect(row.textContent).toMatch(/min\+0,43%/)
    expect(row.textContent).toContain('O‘rta ustuvorlik')
    const asked = calls.find((u) => u.pathname.endsWith('/surveillance/events'))!
    expect(Object.fromEntries(asked.searchParams)).toEqual({ dataset_id: dataset.dataset_id, scope: 'all', status: 'open', product_id: 'lpg', limit: '5' })
    // Mezon waits, and offers no evidence until an event is chosen and its series has loaded with rows.
    expect(screen.getByTestId('mezon').dataset.state).toBe('kutish')
    expect(within(queue).queryByRole('button', { name: 'Dalilni ochish' })).toBeNull()
    await user.click(row)
    await waitFor(() => expect(screen.getByTestId('where').textContent).toContain('event=event%3Ak1'))
    await waitFor(() => expect(screen.getByTestId('mezon').dataset.state).toBe('tanlash'))
    expect(within(queue).queryByRole('button', { name: 'Dalilni ochish' })).toBeNull()
    release()
    await waitFor(() => expect(screen.getByTestId('mezon').dataset.state).toBe('dalil_tayyor'))
    const series = calls.find((u) => u.pathname.includes('/uzex/enterprises/E1'))!
    expect(series.searchParams.get('price_type')).toBe('range_max')
    // The one evidence action opens the largest move's episode.
    await user.click(within(queue).getByRole('button', { name: 'Dalilni ochish' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toMatch(/^\/uzex\/E1\?/))
    const opened = decodeURIComponent(screen.getByTestId('where').textContent ?? '')
    expect(opened).toContain('price_type=range_max')
    expect(opened).toContain('ep-max')
  })

  it('with no open event for the product, says so in one line and lists the scope’s top three, labelled with the scope', async () => {
    const calls = stub((url) =>
      url.searchParams.has('product_id') ? { items: [], total: 0 } : { items: [event('k1'), event('k2', { entity_label: 'INTERNEFT' })], total: 9 },
    )
    renderAt('/monitoring')
    const queue = await screen.findByRole('region', { name: 'Tekshiruv navbati' })
    // One short muted line; the full explanation (the dataset, the scope, how many follow) is its title.
    const note = await within(queue).findByText(/Tanlangan mahsulot bo‘yicha ochiq hodisa yo‘q · barcha shartnomalar ko‘rsatilmoqda/)
    expect(note.getAttribute('title')).toContain('Barcha birja shartnomalari bo‘yicha eng yuqori 2 tasi')
    expect(within(queue).getAllByRole('button')).toHaveLength(2)
    const top = calls.filter((u) => u.pathname.endsWith('/surveillance/events')).at(-1)!
    expect(top.searchParams.has('product_id')).toBe(false)
    expect(top.searchParams.get('limit')).toBe('3')
    // The default product is sugar, the worked example (the open uzex window has no sugar trades).
    expect(calls[0].searchParams.get('product_id')).toBe('sugar')
  })

  it('asks nothing for an account without signals.read (the administrator) and says whose queue it is', async () => {
    granted.delete('signals.read')
    try {
      const calls = stub(() => ({ items: [], total: 0 }))
      renderAt('/monitoring')
      const queue = await screen.findByRole('region', { name: 'Tekshiruv navbati' })
      expect(within(queue).getByText('Signallar navbati Tahlilchi, Tergovchi va Nazoratchi rollari uchun.')).toBeTruthy()
      expect(within(queue).queryByRole('heading', { name: 'Tekshiruv navbati yuklanmadi' })).toBeNull()
      expect(calls).toHaveLength(0)
    } finally {
      granted.add('signals.read')
    }
  })

  it('states a failed request with a retry instead of an empty queue', async () => {
    stub(() => new Error('Snapshot topilmadi'))
    renderAt('/monitoring')
    expect(await screen.findByRole('heading', { name: 'Tekshiruv navbati yuklanmadi' })).toBeTruthy()
  })
})
