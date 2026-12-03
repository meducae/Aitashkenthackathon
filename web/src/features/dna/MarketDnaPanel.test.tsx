// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { DATASETS, dataset, history } from './fixtures.test-helpers'
import MarketDnaPanel from './MarketDnaPanel'

vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
afterEach(() => vi.unstubAllGlobals())

const SET = {
  id: 'set-1', entity_id: 'E1', product_key: 'sugar', price_type: 'retail_shelf',
  window_start: '2025-01-02', window_end: '2025-03-24',
  parameters: [
    { parameter_id: 'wholesale_long_run', component: 'pass_through', label_uz: 'Ulgurji: uzoq muddatli ta’sir (Σβ)', value: 0.9,
      unit: 'elastiklik', uncertainty: { ci_low: 0.7, ci_high: 1.1 }, status: 'estimated', note_uz: null },
  ],
}  // prettier-ignore

type Handler = (url: URL) => { status?: number; body: unknown }

function stubApi(handler: Handler): URL[] {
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

const notFound = { status: 404, body: { title: 'Not found', status: 404, detail: 'yo‘q', code: 'dna_parameters_not_found' } }

function routes(over: Partial<Record<'history' | 'set' | 'datasets', { status?: number; body: unknown }>> = {}): Handler {
  return (url) => {
    const p = url.pathname
    if (p.endsWith('/observations/datasets')) return over.datasets ?? { body: DATASETS }
    if (p.endsWith('/market-dna/decision-history')) return over.history ?? { body: history() }
    if (p.endsWith('/market-dna/parameters')) return over.set ?? { body: SET }
    return { status: 404, body: { title: 'Not found', status: 404, detail: p, code: 'not_found' } }
  }
}

function renderAt(query: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/terminal?${query}`]}>
        <Routes>
          <Route path="/terminal" element={<MarketDnaPanel />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const UNIT = 'entity=E1&product_key=sugar&dataset_id=retail_shelf'

describe('MarketDnaPanel', () => {
  it('reads the unit as known on the replay frame: decisions, the stored parameter set and its intervals', async () => {
    const calls = stubApi(routes())
    renderAt(`${UNIT}&frame=2025-04-01`)
    expect(await screen.findByText('Do‘kon 1')).toBeTruthy()
    expect(screen.getByText('holat: 01.04.2025')).toBeTruthy()
    expect(await screen.findByRole('img', { name: /Ta’sirchanlik \(elastiklik\): 1 ta parametr/ })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'To‘liq profil' }).getAttribute('href')).toBe('/korxonalar/E1?dataset=retail_shelf&product=sugar')
    for (const path of ['/market-dna/decision-history', '/market-dna/parameters']) {
      expect(calls.find((u) => u.pathname.endsWith(path))!.searchParams.get('as_of')).toBe('2025-04-01')
    }
  })

  it('says when no parameter set was known yet, and labels a retrospective reading', async () => {
    stubApi(routes({ set: notFound, history: { body: history({ retrospective: true, retrospective_reasons_uz: ['retail_shelf: nashr sanasi noma’lum: davr tugashidan'] }) } }))
    renderAt(`${UNIT}&frame=2025-02-01`)
    expect(await screen.findByText('Bu holatga saqlangan DNK parametrlari yo‘q.')).toBeTruthy()
    expect(screen.getByText(/Retrospektiv: retail_shelf: nashr sanasi noma’lum/)).toBeTruthy()
  })

  it('asks for a unit, product and dataset before reading anything', async () => {
    const calls = stubApi(routes())
    renderAt('product_key=sugar')
    expect(await screen.findByText('Birlik, mahsulot va maʼlumotlar to‘plamini tanlang.')).toBeTruthy()
    expect(calls.some((u) => u.pathname.includes('/market-dna/'))).toBe(false)
  })

  it('keeps the synthetic sample to the synthetic origin and never reads simulations', async () => {
    const calls = stubApi(routes())
    renderAt('entity=E1&product_key=sugar&dataset_id=uzex_registry_sample')
    fireEvent.click(await screen.findByRole('button', { name: 'Sintetik rejimga o‘tish' }))
    await waitFor(() => expect(calls.some((u) => u.pathname.endsWith('/decision-history'))).toBe(true)) // origin=synthetic now
    vi.unstubAllGlobals()
    const sim = stubApi(routes({ datasets: { body: [...DATASETS, dataset({ dataset_id: 'sim', data_class: 'simulation_output' })] } }))
    renderAt('entity=E1&product_key=sugar&dataset_id=sim&origin=simulated')
    expect(await screen.findAllByText('Bu yerda ko‘rsatilmaydi')).toBeTruthy()
    expect(sim.some((u) => u.pathname.includes('/market-dna/'))).toBe(false)
  })
})
