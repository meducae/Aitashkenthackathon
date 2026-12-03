// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { ToastProvider } from '../../design-system/components'
import { DATASETS, enterpriseSeries, episode, matrix, row } from './fixtures.test-helpers'
import JumpPage from './JumpPage'
import SeriesPage from './SeriesPage'
import { installLayoutStubs } from './testEnv.test-helpers'

vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: () => true }) }))
// jsdom has no canvas: the chart renders its accessible name only.
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
afterEach(() => vi.unstubAllGlobals())

const SLOW = 5000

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

function Where() {
  const location = useLocation()
  return <p data-testid="where">{location.pathname + location.search}</p>
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/uzex/davr" element={<JumpPage />} />
            <Route path="/uzex/:entityId" element={<SeriesPage />} />
          </Routes>
          <Where />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

/** A second seller with no rise on the chosen days. */
const E2 = row({
  series_key: 'ds|E2|sugar|range_min',
  entity_id: 'E2',
  entity_label: 'Korxona E2',
  cells: [
    { date: '2024-01-02', status: 'observed', price: '990', change_pct: null, flags: [] },
    { date: '2024-01-03', status: 'observed', price: '990', change_pct: 0, flags: ['unchanged'] },
    { date: '2024-01-08', status: 'observed', price: '985', change_pct: -0.51, flags: ['decrease'] },
  ],
})

const notFound = { status: 404, body: { title: 'Not found', status: 404, detail: 'yo‘q', code: 'not_found' } }

const routes: Handler = (url) => {
  if (url.pathname.endsWith('/surveillance/datasets')) return { body: DATASETS }
  if (url.pathname.endsWith('/surveillance/uzex/matrix')) return { body: matrix([row(), E2]) }
  if (url.pathname.endsWith('/surveillance/price-episodes')) return { body: { items: [episode()], total: 1, limit: 200, offset: 0 } }
  if (url.pathname.endsWith('/surveillance/rules')) return { body: matrix().rules }
  if (url.pathname.includes('/surveillance/uzex/enterprises/')) return { body: enterpriseSeries() }
  if (url.pathname.endsWith('/sources/freshness')) return { body: [] }
  return notFound
}

const JUMP = '/uzex/davr?dataset=uzex_sugar&product=sugar&price_type=range_min&from=2024-01-03&to=2024-01-05'

describe('JumpPage', () => {
  it('shows every seller of the product side by side over the chosen days, each with its own rise', async () => {
    const calls = stubApi(routes)
    renderAt(JUMP)
    expect(await screen.findByRole('heading', { level: 1, name: 'Birjada shakar · 3–5-yanvar 2024' }, { timeout: SLOW })).toBeTruthy()

    // One request per source: the matrix for the padded days (alphabetical sellers), the episodes overlapping them.
    const m = calls.find((u) => u.pathname.endsWith('/uzex/matrix'))!
    expect(m.searchParams.get('date_from')).toBe('2023-12-27')
    expect(m.searchParams.get('date_to')).toBe('2024-01-12')
    expect(m.searchParams.getAll('product_key')).toEqual(['sugar'])
    expect(m.searchParams.get('price_type')).toBe('range_min')
    expect(m.searchParams.get('sort')).toBe('entity')
    const e = calls.find((u) => u.pathname.endsWith('/price-episodes'))!
    expect([e.searchParams.get('date_from'), e.searchParams.get('date_to')]).toEqual(['2023-12-27', '2024-01-12'])

    const sellers = within(screen.getByRole('list', { name: 'Sotuvchilar' })).getAllByRole('article')
    expect(sellers.map((a) => within(a).getByRole('heading').textContent)).toEqual(['Korxona E1', 'Korxona E2'])

    const [e1, e2] = sellers
    // The first rise and the run of consecutive rises, from the stored episode and the matrix cell.
    expect(within(e1).getByText('Birinchi o‘sish').nextSibling?.textContent).toBe('03.01.2024 · +1,00%')
    expect(within(e1).getByText('Ketma-ket o‘sishlar').nextSibling?.textContent).toBe('2 ta · 03.01.2024 – 05.01.2024 (4 kun)')
    expect(within(e1).getByText('R').nextSibling?.textContent).toBe('+8,00%')
    const evidence = within(e1).getByRole('link', { name: 'Tahlil va manba dalillari' }).getAttribute('href')!
    expect(evidence).toMatch(/^\/uzex\/E1\?/)
    expect(evidence).toContain('episode=E1%3A2024-01-03')
    expect(evidence.endsWith('#dalil')).toBe(true)
    // GAPS 04.5: the episode's price explanation, prefilled on dna's request page
    const explain = new URL(within(e1).getByRole('link', { name: 'Narx izohi' }).getAttribute('href')!, 'http://x')
    expect(explain.pathname).toBe('/narx-izohi')
    expect(explain.searchParams.get('entity')).toBe('E1')
    expect(explain.searchParams.get('start')).toBe('2024-01-03')
    expect(within(e1).getByRole('img').getAttribute('aria-label')).toContain('2 ta ketma-ket')
    // A seller without a rise on those days says so; nothing ties it to the other seller's episode.
    expect(within(e2).getByText('Tanlangan kunlarda o‘sish epizodi yo‘q.')).toBeTruthy()
    expect(within(e2).queryByRole('link', { name: 'Tahlil va manba dalillari' })).toBeNull()

    // Source and export are one step away; the panels are stated as separate series.
    expect(screen.getAllByRole('link', { name: /www\.uzex\.uz/ }).length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: 'Excel (.xlsx)' })).toBeTruthy()
    expect(screen.getByText(/tovar oqimi yoki sabab bog‘liqligi ko‘rsatilmaydi/)).toBeTruthy()
    expect(screen.getByText(/ko‘rsatilgan davr 02\.01\.2024 – 08\.01\.2024/)).toBeTruthy()
  })

  it('is reached from an episode on the series page', async () => {
    stubApi(routes)
    renderAt('/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&episode=E1%3A2024-01-03')
    const jump = await screen.findByRole('link', { name: 'Shu kunlarda barcha sotuvchilar' }, { timeout: SLOW })
    // Beside it, the investigation entry for this episode (scoped to its product, days and class).
    expect(within(jump.parentElement!).getByRole('button', { name: /Tekshiruv ochish/ })).toBeTruthy()
    fireEvent.click(jump)
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe(JUMP), { timeout: SLOW })
    expect(await screen.findByRole('list', { name: 'Sotuvchilar' }, { timeout: SLOW })).toBeTruthy()
  })

  it('asks for a period when the link is incomplete', async () => {
    stubApi(routes)
    renderAt('/uzex/davr?dataset=uzex_sugar&product=sugar')
    expect(await screen.findByText('Davr tanlanmagan')).toBeTruthy()
  })

  it('shows the problem and a retry when the matrix fails', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/uzex/matrix') ? { status: 500, body: { title: 'Xato', status: 500, detail: 'Snapshot topilmadi', code: 'x' } } : routes(url),
    )
    renderAt(JUMP)
    expect(await screen.findByText('Sotuvchilar narxi yuklanmadi', undefined, { timeout: SLOW })).toBeTruthy()
    expect(screen.getByRole('button', { name: /Qayta urinish/ })).toBeTruthy()
  })

  it('says so when no seller has prices on those days', async () => {
    stubApi((url) => (url.pathname.endsWith('/uzex/matrix') ? { body: matrix([], { dates: [] }) } : routes(url)))
    renderAt(JUMP)
    expect(await screen.findByText('Bu davrda sotuvchi narxi yo‘q', undefined, { timeout: SLOW })).toBeTruthy()
  })

  it('keeps synthetic evaluation data behind its mode', async () => {
    const synthetic = matrix([row()], {
      context: { dataset_id: 'uzex_registry_sample', dataset_label: 'Tashkilotchi namunasi', provenance: 'synthetic_evaluation', coverage_start: '2024-01-02', coverage_end: '2024-01-08' },
    })
    stubApi((url) => (url.pathname.endsWith('/uzex/matrix') ? { body: synthetic } : routes(url)))
    renderAt(JUMP.replace('uzex_sugar', 'uzex_registry_sample'))
    expect(await screen.findByText('Sintetik baholash maʼlumoti', undefined, { timeout: SLOW })).toBeTruthy()
    expect(screen.queryByRole('list', { name: 'Sotuvchilar' })).toBeNull()
  })
})
