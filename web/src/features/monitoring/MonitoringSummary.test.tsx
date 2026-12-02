// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { DATASETS, episode, signal } from '../uzex/fixtures.test-helpers'
import { MonitoringSummary } from './MonitoringSummary'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))

beforeEach(() => {
  permissions.clear()
  permissions.add('signals.read')
})
afterEach(() => vi.unstubAllGlobals())

type Handler = (url: URL) => { status?: number; body: unknown }

function stubApi(handler: Handler) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      const { status = 200, body } = handler(url)
      return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}

const page = <T,>(items: T[], total = items.length) => ({ items, total, limit: 3, offset: 0 })

const routes: Handler = (url) => {
  const p = url.pathname
  // The synthetic sample is listed first on purpose: the summary must still pick the observed dataset.
  if (p.endsWith('/surveillance/datasets')) return { body: [...DATASETS.filter((d) => d.data_class === 'synthetic_evaluation'), ...DATASETS.filter((d) => d.data_class !== 'synthetic_evaluation')] }
  if (p.endsWith('/surveillance/price-episodes')) return { body: page([episode({ status: 'ongoing', cumulative_pct: 3.1 })], 7) }
  if (p.endsWith('/surveillance/signals')) return { body: page([signal({ priority_tier: 'high' })], 4) }
  return { status: 404, body: { title: 'Not found', status: 404, detail: p, code: 'not_found' } }
}

function renderSummary() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <MonitoringSummary />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const plain = (s: string | null) => (s ?? '').replace(/ | /g, ' ')

describe('MonitoringSummary', () => {
  it('summarises the observed dataset only, with its class, ongoing episodes, leads and a link to /monitoring', async () => {
    const calls = stubApi(routes)
    renderSummary()
    const region = await screen.findByRole('region', { name: 'Monitoring' })
    const list = await within(region).findByRole('list')
    expect(within(list).getAllByRole('listitem')).toHaveLength(1)
    expect(plain(within(list).getByText(/3,10/).textContent)).toBe('+3,10%')
    expect(within(region).getByText('7')).toBeTruthy()
    expect(await within(region).findByText('4')).toBeTruthy()
    expect(within(region).getByText('Kuzatilgan · ochiq manba')).toBeTruthy()
    expect(within(region).getByRole('link', { name: 'Monitoring markaziga o‘tish' }).getAttribute('href')).toBe('/monitoring')
    // Only the observed dataset is queried; the synthetic sample never is.
    const ids = calls.filter((u) => u.pathname.includes('/surveillance/') && !u.pathname.endsWith('/datasets')).map((u) => u.searchParams.get('dataset_id'))
    expect(new Set(ids)).toEqual(new Set(['uzex_sugar']))
    expect(region.textContent).not.toMatch(/namuna|Sintetik/i)
  })

  it('does not call the signals API without signals.read', async () => {
    permissions.clear()
    const calls = stubApi(routes)
    renderSummary()
    await screen.findByRole('list')
    expect(calls.some((u) => u.pathname.endsWith('/surveillance/signals'))).toBe(false)
    expect(screen.queryByText(/Ustuvor yo‘nalishlar/)).toBeNull()
  })

  it('says when the snapshot is not built and when there is no observed dataset', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/surveillance/datasets')
        ? { status: 503, body: { title: 'Xizmat', status: 503, detail: 'Snapshot qurilmagan.', code: 'no_snapshot' } }
        : routes(url),
    )
    const first = renderSummary()
    expect(await screen.findByText(/snapshot hali qurilmagan/)).toBeTruthy()
    first.unmount()
    stubApi((url) => (url.pathname.endsWith('/surveillance/datasets') ? { body: DATASETS.filter((d) => d.data_class === 'synthetic_evaluation') } : routes(url)))
    renderSummary()
    expect(await screen.findByText('Kuzatilgan maʼlumotlar to‘plami hali yuklanmagan.')).toBeTruthy()
  })
})
