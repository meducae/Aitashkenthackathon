// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { ToastProvider } from '../../design-system/components'
import { DATASETS, enterpriseSeries, matrix, row, signal } from './fixtures.test-helpers'
import SeriesPage from './SeriesPage'
import { installLayoutStubs } from './testEnv.test-helpers'
import UzexPage from './UzexPage'

vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: () => true }) }))
// jsdom has no canvas; the chart host is covered by its own tests, so it renders its accessible name only.
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))
// The series chart is PriceChart (tested on its own with the library mocked); here its inputs are recorded.
const priceCharts = vi.hoisted(() => [] as Record<string, unknown>[])
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: (props: { title: string } & Record<string, unknown>) => {
    priceCharts.push(props)
    return <div role="img" aria-label={props.title} />
  },
}))

beforeAll(() => installLayoutStubs())

/** Waiting time for states behind requests and router transitions under a loaded full-suite run. */
const SLOW = 5000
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

function Where() {
  const location = useLocation()
  return <p data-testid="where">{location.pathname + location.search}</p>
}

function renderAt(path: string, extra?: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/uzex" element={<UzexPage />} />
            <Route path="/uzex/:entityId" element={<SeriesPage />} />
          </Routes>
          <Where />
          {extra}
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

const routes: Handler = (url) => {
  if (url.pathname.endsWith('/surveillance/datasets')) return { body: DATASETS }
  if (url.pathname.endsWith('/surveillance/uzex/matrix')) return { body: matrix() }
  if (url.pathname.endsWith('/surveillance/rules')) return { body: matrix().rules }
  if (url.pathname.includes('/surveillance/uzex/enterprises/')) return { body: enterpriseSeries() }
  return { status: 404, body: { title: 'Not found', status: 404, detail: 'yo‘q', code: 'not_found' } }
}

describe('UzexPage', () => {
  it('loads the first observed dataset and requests the matrix with the URL filters', async () => {
    const calls = stubApi(routes)
    renderAt('/uzex?mode=non_decreasing&min_move=0.5&product=sugar')
    expect(await screen.findByRole('grid', { name: /Narx matritsasi/ })).toBeTruthy()
    const matrixCall = calls.find((u) => u.pathname.endsWith('/uzex/matrix'))!
    expect(matrixCall.searchParams.get('dataset_id')).toBe('uzex_sugar')
    expect(matrixCall.searchParams.get('mode')).toBe('non_decreasing')
    expect(matrixCall.searchParams.get('min_move_pct')).toBe('0.5')
    expect(matrixCall.searchParams.getAll('product_key')).toEqual(['sugar'])
    // Observed data: no synthetic label, and the source attribution links to uzex.uz.
    expect(screen.queryByText('Sintetik baholash — tashkilotchi namunasi')).toBeNull()
    // decision 54: in the header and under the matrix itself
    expect(screen.getAllByRole('link', { name: /www\.uzex\.uz/ })).toHaveLength(2)
  })

  it('shows the synthetic registry only in synthetic evaluation mode, with its persistent label', async () => {
    const calls = stubApi(routes)
    renderAt('/uzex?eval=1')
    expect(await screen.findByText('Sintetik baholash — tashkilotchi namunasi')).toBeTruthy()
    await waitFor(() => expect(calls.some((u) => u.searchParams.get('dataset_id') === 'uzex_registry_sample')).toBe(true))
  })

  it('opens the organizer sample as labelled demo data when the snapshot has no observed series, its links in eval mode', async () => {
    const calls = stubApi((url) =>
      url.pathname.endsWith('/surveillance/datasets') ? { body: DATASETS.filter((d) => d.data_class === 'synthetic_evaluation') } : routes(url),
    )
    renderAt('/uzex')
    expect(await screen.findByRole('grid', { name: /Narx matritsasi/ })).toBeTruthy()
    expect(calls.find((u) => u.pathname.endsWith('/uzex/matrix'))?.searchParams.get('dataset_id')).toBe('uzex_registry_sample')
    // Never shown as real: the sample's class badge and the demo badge; no "not loaded" empty state.
    expect(screen.getByText('Namuna maʼlumot')).toBeTruthy()
    expect(screen.queryByText('Kunlik narx qatorlari hali yuklanmagan')).toBeNull()
    // The mode switch shows what is on screen: on, locked, with the reason.
    const mode = screen.getByRole('switch', { name: 'Sintetik baholash rejimi' }) as HTMLInputElement
    expect(mode.checked).toBe(true)
    expect(mode.disabled).toBe(true)
    expect(screen.getByText(/Kuzatilgan narx qatori yo‘q: namuna ko‘rsatilmoqda\./)).toBeTruthy()
    const grid = screen.getByRole('grid')
    fireEvent.focus(grid)
    fireEvent.keyDown(grid, { key: 'ArrowLeft' })
    fireEvent.keyDown(grid, { key: 'ArrowLeft' })
    fireEvent.click(await screen.findByRole('button', { name: 'Epizod tahlili' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toMatch(/dataset=uzex_registry_sample.*&eval=1$/))
  })

  it('shows observed data without the demo badge', async () => {
    stubApi(routes)
    renderAt('/uzex')
    expect(await screen.findByRole('grid', { name: /Narx matritsasi/ })).toBeTruthy()
    expect(screen.queryByText('Namuna maʼlumot')).toBeNull()
  })

  it('refuses a synthetic dataset named in the URL outside synthetic mode', async () => {
    const calls = stubApi(routes)
    renderAt('/uzex?dataset=uzex_registry_sample')
    expect(await screen.findByText('Bu to‘plam boshqa rejimda ochiladi')).toBeTruthy()
    expect(calls.some((u) => u.pathname.endsWith('/uzex/matrix'))).toBe(false)
  })

  it('shows an empty state with a way back when no row matches', async () => {
    stubApi((url) => (url.pathname.endsWith('/uzex/matrix') ? { body: matrix([]) } : routes(url)))
    renderAt('/uzex?product=sugar')
    // Each step waits for its state (the empty state, then the URL after the router transition), with room for a
    // loaded full-suite run, instead of relying on the 1 s default.
    expect(await screen.findByText('Filtrlarga mos qator yo‘q', undefined, { timeout: SLOW })).toBeTruthy()
    fireEvent.click(await screen.findByRole('button', { name: 'Filtrlarni tozalash' }, { timeout: SLOW }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/uzex'), { timeout: SLOW })
  })

  it('shows the API problem and a retry when the matrix fails', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/uzex/matrix')
        ? { status: 500, body: { title: 'Xato', status: 500, detail: 'Snapshot topilmadi', code: 'snapshot_missing', request_id: 'abcdef123456' } }
        : routes(url),
    )
    renderAt('/uzex')
    expect(await screen.findByText('Matritsa yuklanmadi')).toBeTruthy()
    expect(screen.getByText(/Snapshot topilmadi \(so‘rov: abcdef12\)/)).toBeTruthy()
    expect(screen.getByRole('button', { name: /Qayta urinish|qayta/i })).toBeTruthy()
  })

  it('treats a missing snapshot as a state, not an error, and points to the CSV check', async () => {
    const calls = stubApi((url) =>
      url.pathname.endsWith('/surveillance/datasets')
        ? { status: 503, body: { title: 'Xizmat', status: 503, detail: 'Snapshot qurilmagan.', code: 'no_snapshot' } }
        : routes(url),
    )
    renderAt('/uzex')
    expect(await screen.findByText('Tahliliy snapshot hali qurilmagan')).toBeTruthy()
    // No retries of a state that cannot change by retrying.
    expect(calls.filter((u) => u.pathname.endsWith('/surveillance/datasets'))).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: 'CSV tekshiruviga o‘tish' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/uzex?tab=csv'))
    expect(screen.getByRole('button', { name: 'Tekshirish' })).toBeTruthy()
  })

  it('opens the episode analysis page from the inspector', async () => {
    stubApi(routes)
    renderAt('/uzex')
    const grid = await screen.findByRole('grid')
    fireEvent.focus(grid)
    fireEvent.keyDown(grid, { key: 'ArrowLeft' })
    fireEvent.keyDown(grid, { key: 'ArrowLeft' })
    fireEvent.click(await screen.findByRole('button', { name: 'Epizod tahlili' }))
    await waitFor(() =>
      expect(screen.getByTestId('where').textContent).toBe('/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&date=2024-01-05'),
    )
    expect(await screen.findByRole('heading', { level: 1, name: 'Korxona E1' })).toBeTruthy()
    // The analysis shows API values: R and the formula with the recorded before and end prices.
    expect(screen.getByText(/Kunlik foizlar yig‘indisi emas/)).toBeTruthy()
    expect(screen.getByRole('heading', { name: /Dalil qatorlari \(4\)/ })).toBeTruthy()
    expect(screen.getAllByText('Keskin kunlik o‘sish').length).toBeGreaterThan(0)
    // The price type appears by its label, not its code; an observed source shows its owner.
    expect(await screen.findByText(/· Minimal narx ·/)).toBeTruthy()
    expect(screen.queryByText(/· range_min ·/)).toBeNull()
    expect(screen.getByText(/Egasi/)).toBeTruthy()
    // The series on PriceChart: its episodes shaded (the selected one stronger), its previous price as a level, its
    // signals as markers, and the drill-down opening on the episode's window.
    expect(priceCharts.at(-1)).toMatchObject({
      unit: 'so‘m/t',
      episodes: [{ id: 'E1:2024-01-03', from: '2024-01-02', to: '2024-01-05' }],
      selectedEpisode: 'E1:2024-01-03',
      levels: [{ id: 'before', value: 1000 }],
      markers: [{ id: 'signal:s1', kind: 'signal', label: 'Keskin kunlik o‘sish' }],
    })
    expect(priceCharts.at(-1)?.from).toBeTruthy()
  })

  it('traces the episode rows to their stored file, line and raw row, and states the as-of date', async () => {
    const lineageCalls: string[] = []
    stubApi((url) => {
      if (url.pathname.endsWith('/sources/freshness')) {
        return {
          body: [{ source_id: 'uzex_sugar', expected_cadence: 'P1D', status: 'fresh', last_received_at: null, last_success_at: null, data_coverage_end: '2024-01-08', age_days: 0 }],
        }
      }
      if (url.pathname.endsWith('/sources/lineage')) {
        const id = url.searchParams.get('observation_id')!
        lineageCalls.push(id)
        const date = id.replace('obs-', '')
        return {
          body: {
            dataset_id: 'uzex_sugar', data_class: 'observed_public', observation_id: id, table: 'obs.price_observations', obs_date: date,
            entity_label: 'Korxona E1', product_key: 'sugar', price_type: 'range_min', value: '1000.0000', unit_label: 'so‘m/t',
            reliability_state: 'accepted', line: 10,
            file: { file_id: 'f', name: 'uzex.csv', sha256: 'ab'.repeat(32), bytes: 2048, rows: 40, origin_ref: null },
            ingestion_runs: [{ id: 'r', status: 'succeeded', mode: 'full', started_at: null, finished_at: '2026-12-02T08:35:00Z' }],
            raw: { sana: date, narx: '1000.00' }, snapshot_id: 's',
          },
        }
      }
      return routes(url)
    })
    renderAt('/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&date=2024-01-05')
    const panel = await screen.findByRole('region', { name: 'Manba dalillari' })
    expect(await within(panel).findByText(/uzex\.csv · 40 qator/)).toBeTruthy()
    expect(within(panel).getByText('ab'.repeat(32))).toBeTruthy()
    expect(within(panel).getAllByText('mos').length).toBe(lineageCalls.length)
    expect(lineageCalls.length).toBeGreaterThan(0)
    expect(screen.getAllByText(/holati: \d{2}\.\d{2}\.\d{4}/).length).toBeGreaterThan(0)
    expect(screen.queryByText('eskirgan')).toBeNull()
  })

  it('looks up the open cases of all the series signals once, and links each card to its own case', async () => {
    const second = signal({ id: 's2', signal_key: 'persistent:E1:2024-01-05', kind: 'persistent_price_increase', title: 'Barqaror o‘sish' })
    const caseCalls: URL[] = []
    stubApi((url) => {
      if (url.pathname.endsWith('/api/v1/cases')) {
        caseCalls.push(url)
        return {
          body: {
            items: [
              { id: 'c-open', status: 'in_review', matched_signal_keys: ['sudden:E1:2024-01-05'] },
              // A closed case does not count as the signal's open investigation.
              { id: 'c-closed', status: 'closed_no_action', matched_signal_keys: ['persistent:E1:2024-01-05'] },
            ],
          },
        }
      }
      if (url.pathname.includes('/surveillance/uzex/enterprises/')) return { body: enterpriseSeries({ signals: [signal(), second] }) }
      return routes(url)
    })
    renderAt('/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&date=2024-01-05')
    const sudden = (await screen.findAllByRole('article', { name: 'Keskin kunlik o‘sish' }, { timeout: SLOW }))[0]
    expect(await within(sudden).findByRole('link', { name: 'Gipotezalar' }, { timeout: SLOW })).toBeTruthy()
    expect(within(sudden).getByRole('link', { name: 'Gipotezalar' }).getAttribute('href')).toBe('/tekshiruvlar/c-open/gipotezalar')
    const persistent = screen.getAllByRole('article', { name: 'Barqaror o‘sish' })[0]
    expect(within(persistent).getByRole('button', { name: 'Tekshiruv ochish' })).toBeTruthy()
    // Every card on the page shared one request carrying both keys.
    expect(caseCalls).toHaveLength(1)
    expect(caseCalls[0].searchParams.getAll('signal_key').sort()).toEqual(['persistent:E1:2024-01-05', 'sudden:E1:2024-01-05'])
  })

  it('shows no owner identifier for a synthetic sample series (sellers appear as codes only)', async () => {
    const sample = enterpriseSeries({ owner_id: '921912462', entity_label: 'S-1a2b3c' })
    sample.context = { ...sample.context, dataset_id: 'uzex_registry_sample', provenance: 'synthetic_evaluation' }
    stubApi((url) => (url.pathname.includes('/surveillance/uzex/enterprises/') ? { body: sample } : routes(url)))
    renderAt('/uzex/S1?dataset=uzex_registry_sample&product=sugar&price_type=executed&eval=1')
    expect(await screen.findByRole('heading', { level: 1, name: 'S-1a2b3c' })).toBeTruthy()
    expect(screen.queryByText(/Egasi/)).toBeNull()
    expect(screen.queryByText(/921912462/)).toBeNull()
  })

  it('gives every form field of the filters a name or an id (Chrome flags unnamed fields)', async () => {
    stubApi(routes)
    renderAt('/uzex')
    await screen.findByRole('grid')
    const unnamed = [...document.querySelectorAll('input, select, textarea')].filter(
      (el) => (el as HTMLInputElement).type !== 'hidden' && !el.id && !el.getAttribute('name'),
    )
    expect(unnamed.map((el) => el.outerHTML.slice(0, 120))).toEqual([])
  })

  it('keeps rows from a second page addressable by their absolute index', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/uzex/matrix')
        ? { body: matrix([row()], { total_rows: 150, offset: 100 }) }
        : routes(url),
    )
    renderAt('/uzex?page=1')
    const grid = await screen.findByRole('grid')
    expect(grid.getAttribute('aria-rowcount')).toBe('151')
    expect(screen.getAllByRole('row')[1].getAttribute('aria-rowindex')).toBe('102')
  })
})
