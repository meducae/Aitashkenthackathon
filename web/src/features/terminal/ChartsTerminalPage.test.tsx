// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation, useNavigate, type NavigateFunction } from 'react-router'
import { useEffect } from 'react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { useTerminalState } from '../../workspace/terminal'
import { dataset, seriesResult } from '../goods/fixtures.test-helpers'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import ChartsTerminalPage from './ChartsTerminalPage'

vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: () => true }) }))
// PriceChart is tested on its own with the library mocked; here its inputs are recorded.
const charts = vi.hoisted(() => [] as Record<string, unknown>[])
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: (props: { title: string; onIntervalChange?: (r: string) => void } & Record<string, unknown>) => {
    charts.push(props)
    return (
      <div role="img" aria-label={props.title}>
        <button type="button" onClick={() => props.onIntervalChange?.('3M')}>
          3O
        </button>
      </div>
    )
  },
}))
// The DNA inspector reads the same terminal state; the stand-in shows what it reads.
vi.mock('../dna/pages', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../dna/pages')>()),
  MarketDnaPanel: () => {
    const [s] = useTerminalState()
    return <p data-testid="dna">{`${s.dataset_id}|${s.product_key}|${s.price_type}|${s.range}`}</p>
  },
}))

beforeAll(() => installLayoutStubs())
afterEach(() => {
  charts.length = 0
  vi.unstubAllGlobals()
})

const DATASETS = [
  dataset({
    product_keys: [
      { product_key: 'sugar', label: 'Shakar', spec_label: 'TS-2' },
      { product_key: 'flour', label: 'Un', spec_label: null },
    ],
  }),
  dataset({ dataset_id: 'sample', label: 'Tashkilotchi namunasi', data_class: 'synthetic_evaluation' }),
]

function stubApi() {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      const body = url.pathname.endsWith('/observations/datasets')
        ? DATASETS
        : url.pathname.endsWith('/observations/series')
          ? seriesResult({ title_uz: `${url.searchParams.get('product_key')} · ${url.searchParams.get('price_type')}` })
          : {}
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

const nav: { go?: NavigateFunction; search?: string } = {}
function Probe() {
  const go = useNavigate()
  const { search } = useLocation()
  useEffect(() => {
    nav.go = go
    nav.search = search
  }, [go, search])
  return null
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <ChartsTerminalPage />
        <Probe />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Price terminal (/grafik)', () => {
  it('shows the first exchange dataset’s first product and writes that selection to the shared state', async () => {
    stubApi()
    renderAt('/grafik')
    expect(await screen.findByRole('img', { name: 'sugar · range_min' })).toBeTruthy()
    await waitFor(() => expect(screen.getByTestId('dna').textContent).toBe('uzex_sugar|sugar|range_min|null'))
    await waitFor(() => expect(nav.search).toBe('?product_key=sugar&dataset_id=uzex_sugar&price_type=range_min'))
    // The synthetic sample is not offered under the observed origin.
    expect(charts.at(-1)).toMatchObject({ unit: 'so‘m/t', disclosure: { source: 'uzex.uz shakar savdolari', frequency: 'kunlik' } })
  })

  it('syncs a product picked in the watch list and the chart’s interval to every panel, and Back restores them', async () => {
    const user = userEvent.setup()
    stubApi()
    renderAt('/grafik?dataset_id=uzex_sugar&product_key=sugar&price_type=range_min')
    await screen.findByRole('img', { name: 'sugar · range_min' })
    const watch = screen.getByRole('list', { name: 'To‘plamdagi tovarlar' })
    expect(within(watch).getByRole('button', { name: /Shakar/ }).getAttribute('aria-current')).toBe('true')
    await user.click(within(watch).getByRole('button', { name: /Un/ }))
    expect(await screen.findByRole('img', { name: 'flour · range_min' })).toBeTruthy()
    expect(screen.getByTestId('dna').textContent).toBe('uzex_sugar|flour|range_min|null')
    await user.click(screen.getByRole('button', { name: '3O' }))
    await waitFor(() => expect(screen.getByTestId('dna').textContent).toBe('uzex_sugar|flour|range_min|3M'))
    expect(charts.at(-1)?.interval).toBe('3M')
    act(() => void nav.go!(-1))
    await waitFor(() => expect(screen.getByTestId('dna').textContent).toBe('uzex_sugar|flour|range_min|null'))
    act(() => void nav.go!(-1))
    expect(await screen.findByRole('img', { name: 'sugar · range_min' })).toBeTruthy()
    expect(screen.getByTestId('dna').textContent).toBe('uzex_sugar|sugar|range_min|null')
  })

  it('shows the synthetic sample only in its own origin, and no simulation at all', async () => {
    stubApi()
    const { unmount } = renderAt('/grafik?origin=synthetic')
    await waitFor(() => expect(screen.getByTestId('dna').textContent).toBe('sample|sugar|range_min|null'))
    unmount()
    renderAt('/grafik?origin=simulated')
    expect(await screen.findByText('Simulyatsiya narx grafigida ko‘rsatilmaydi')).toBeTruthy()
    expect(screen.queryByRole('img')).toBeNull()
  })
})
