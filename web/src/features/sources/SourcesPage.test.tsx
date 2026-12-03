// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { ToastProvider } from '../../design-system/components'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { CALIBRATIONS, DATASETS, DOCUMENTS, PARAMETERS, QUALITY, RUN, RUNS, SNAPSHOTS, SOURCES } from './fixtures.test-helpers'
import SourcesPage from './SourcesPage'

// Testing Library collapses the narrow no-break space of formatted numbers in the page, not in the expected string:
// expected texts below use plain spaces.
beforeAll(() => installLayoutStubs())
afterEach(() => vi.unstubAllGlobals())

type Reply = { status?: number; body: unknown }

const ROUTES: Record<string, unknown> = {
  '/api/v1/sources': SOURCES,
  '/api/v1/sources/datasets': DATASETS,
  '/api/v1/sources/datasets/uzex_monitoring/quality': QUALITY,
  '/api/v1/sources/runs': RUNS,
  '/api/v1/sources/runs/run-1': RUN,
  '/api/v1/sources/snapshots': SNAPSHOTS,
  '/api/v1/regulatory/documents': DOCUMENTS,
  '/api/v1/simulation/parameters': PARAMETERS,
  '/api/v1/calibration/runs': CALIBRATIONS,
}

function problem(status: number, code: string, detail: string): Reply {
  return { status, body: { type: `https://xray.local/problems/${code}`, title: code, status, detail, code } }
}

function stubApi(override: Record<string, Reply> = {}) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      const reply = override[url.pathname] ?? (url.pathname in ROUTES ? { body: ROUTES[url.pathname] } : problem(404, 'not_found', url.pathname))
      const status = reply.status ?? 200
      return new Response(JSON.stringify(reply.body), {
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
            <Route path="/manbalar" element={<SourcesPage />} />
          </Routes>
          <Where />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('SourcesPage', () => {
  it('lists sources with class, integration state and freshness; the fiscal source is a prerequisite with no data', async () => {
    stubApi()
    renderAt('/manbalar')
    const table = await screen.findByRole('table', { name: 'Ma’lumot manbalari' })
    const fiscal = within(table).getByText('Soliq: fiskal cheklar').closest('tr') as HTMLElement
    expect(within(fiscal).getByText('Ruxsat kutilmoqda')).toBeTruthy()
    expect(within(fiscal).getByText(/GAPS 01\.F7, 01\.D6/)).toBeTruthy()
    expect(within(fiscal).getByText('Ma’lumot yo‘q')).toBeTruthy()
    expect(within(fiscal).getByText('Joriy snapshotda bu manbadan kuzatuv yo‘q.')).toBeTruthy()
    expect(within(fiscal).getByText('0 fayl')).toBeTruthy()

    const cbu = within(table).getByText('MB rasmiy kursi').closest('tr') as HTMLElement
    expect(within(cbu).getByText('Eskirgan')).toBeTruthy()
    expect(within(cbu).getByText('16.10.2026 gacha · 47 kun oldin · kunlik')).toBeTruthy()
    expect(within(cbu).getByText('Muvaffaqiyatli')).toBeTruthy()
    expect(within(cbu).getByRole('link', { name: /cbu\.uz/ }).getAttribute('href')).toBe('https://cbu.uz/uz/arkhiv-kursov-valyut/')

    // The note two sources share is shown once, above the table, not in each row.
    expect(screen.getAllByText('Jonli yangilash o‘chirilgan (sinov): ma’lumot saqlangan fayllardan.')).toHaveLength(1)
    expect(screen.getByText('2 manba uchun')).toBeTruthy()
  })

  it('shows each source’s freshness as a compact row, stale sources first, with its date, cadence and age', async () => {
    stubApi()
    renderAt('/manbalar')
    const board = await screen.findByRole('region', { name: 'Manbalar yangiligi' })
    const rows = within(board).getAllByRole('listitem')
    expect(rows[0].getAttribute('data-status')).toBe('stale')
    expect(within(rows[0]).getByText('MB rasmiy kursi')).toBeTruthy()
    expect(within(rows[0]).getByText('16.10.2026')).toBeTruthy()
    expect(within(rows[0]).getByText('kunlik')).toBeTruthy()
    expect(within(rows[0]).getByText('47 kun')).toBeTruthy()
    expect(within(rows[0]).getByText('Eskirgan')).toBeTruthy()
    expect(rows.at(-1)?.getAttribute('data-status')).toBe('never')
    const stale = rows.filter((r) => r.getAttribute('data-status') === 'stale').length
    expect(board.querySelector('[data-status="stale"]')?.textContent).toBe(`Eskirgan: ${stale}`)
  })

  it('shows the snapshot inventory and a dataset’s quality report in a drawer', async () => {
    const calls = stubApi()
    renderAt('/manbalar?tab=toplamlar')
    const row = (await screen.findByText('uzex.uz narx darajalari')).closest('tr') as HTMLElement
    expect(within(row).getByText('21.09.2026 – 16.10.2026')).toBeTruthy()
    expect(within(row).getByText('20 savdo kuni / 26 kun')).toBeTruthy()
    fireEvent.click(within(row).getByRole('button', { name: 'Sifat hisoboti: uzex.uz narx darajalari' }))

    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText('Sifat qoidalari (2, buzilgani 1)')).toBeTruthy()
    expect(within(dialog).getByText('Qabul qilingan:')).toBeTruthy()
    expect(within(dialog).getByText('47966262ade4')).toBeTruthy()
    expect(within(dialog).getByText('Kunlik minimal va maksimal narx; bitim darajasidagi ma’lumot emas.')).toBeTruthy()
    expect(calls.some((u) => u.pathname === '/api/v1/sources/datasets/uzex_monitoring/quality')).toBe(true)
  })

  it('keeps run filters and the open run in the URL and shows drift, errors and the source’s class', async () => {
    const calls = stubApi()
    renderAt('/manbalar?tab=yuklash&source=cbu_rates&offset=25')
    const row = (await screen.findByText('1 765 qator · 1 764 qabul · 1 rad')).closest('tr') as HTMLElement
    const runsCall = calls.find((u) => u.pathname === '/api/v1/sources/runs')
    expect(runsCall?.searchParams.get('source_id')).toBe('cbu_rates')
    expect(runsCall?.searchParams.get('offset')).toBe('25')
    expect(screen.getByText('26–26 / 30')).toBeTruthy()

    fireEvent.click(within(row).getByRole('button', { name: /^Tafsilotni ochish: MB rasmiy kursi · / }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toContain('run=run-1'))
    const dialog = await screen.findByRole('dialog', { name: /^Yuklash: MB rasmiy kursi · / })
    expect(await within(dialog).findByText('kutilmagan ustunlar: CcyNm_XX')).toBeTruthy()
    expect(within(dialog).getByText('Kurs son emas')).toBeTruthy()
    expect(within(dialog).getByText('To‘liq')).toBeTruthy()
    // The file declares no class of its own: it carries its source's.
    expect(within(dialog).getByText('Kuzatilgan · ochiq manba')).toBeTruthy()
  })

  it('pages runs through the URL and closes a run without losing the filters', async () => {
    const calls = stubApi()
    renderAt('/manbalar?tab=yuklash&source=cbu_rates')
    fireEvent.click(await screen.findByRole('button', { name: 'Keyingi' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/manbalar?tab=yuklash&source=cbu_rates&offset=25'))
    await waitFor(() => expect(calls.some((u) => u.pathname === '/api/v1/sources/runs' && u.searchParams.get('offset') === '25')).toBe(true))

    fireEvent.click(await screen.findByRole('button', { name: /^Tafsilotni ochish: / }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toContain('run=run-1'))
    fireEvent.click(await screen.findByRole('button', { name: 'Panelni yopish' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/manbalar?tab=yuklash&source=cbu_rates&offset=25'))
  })

  it('offers the first page when the URL points past the last run, and ignores an unknown status', async () => {
    const calls = stubApi({ '/api/v1/sources/runs': { body: { items: [], total: 30, limit: 25, offset: 1000 } } })
    renderAt('/manbalar?tab=yuklash&offset=1000&status=nonsense')
    expect(await screen.findByText('Bu sahifada yuklash yo‘q')).toBeTruthy()
    expect(calls.find((u) => u.pathname === '/api/v1/sources/runs')?.searchParams.has('status')).toBe(false)
    fireEvent.click(screen.getByRole('button', { name: 'Birinchi sahifaga' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/manbalar?tab=yuklash'))
  })

  it('shows a failed run-detail request inside the drawer', async () => {
    stubApi({ '/api/v1/sources/runs/run-x': problem(404, 'not_found', 'Yuklash topilmadi.') })
    renderAt('/manbalar?tab=yuklash&run=run-x')
    const dialog = await screen.findByRole('dialog', { name: 'Yuklash tafsiloti' })
    expect(await within(dialog).findByText('Yuklash tafsiloti yuklanmadi')).toBeTruthy()
  })

  it('lists each regulatory document’s stored editions with their hash', async () => {
    stubApi()
    renderAt('/manbalar?tab=hujjatlar')
    expect(await screen.findByText('PQ-3386-son qaror')).toBeTruthy()
    expect(screen.getByText('Amaldagi')).toBeTruthy()
    expect(screen.getByText('Eskirgan tahrir')).toBeTruthy()
    expect(screen.getByText('7f2f8c6ff77a')).toBeTruthy()
  })

  it('shows parameter provenance and says calibration has not run', async () => {
    stubApi()
    renderAt('/manbalar?tab=metod')
    expect(await screen.findByText('fx_initial_level')).toBeTruthy()
    expect(screen.getByText('12 700 so‘m/USD')).toBeTruthy()
    expect(screen.getByText('Boshlang‘ich qiymatlar (kalibrlanmagan)')).toBeTruthy()
    expect(screen.getAllByText('Ssenariy farazi').length).toBeGreaterThan(0)
    expect(await screen.findByText('Kalibrlash hali bajarilmagan: parametrlar ssenariy farazlari.')).toBeTruthy()
  })

  it('opens the detector method tab that /metodologiya redirects to', () => {
    stubApi()
    renderAt('/manbalar?tab=usul')
    expect(screen.getByRole('tab', { name: 'Detektor usuli' }).getAttribute('aria-selected')).toBe('true')
  })

  it('marks the current snapshot', async () => {
    stubApi()
    renderAt('/manbalar?tab=snapshot')
    const row = (await screen.findByText('snp_test')).closest('tr') as HTMLElement
    expect(within(row).getByText('Joriy')).toBeTruthy()
    expect(within(row).getByText('Tayyor')).toBeTruthy()
    expect(within(row).getByText('300,5')).toBeTruthy()
  })

  it('explains a missing snapshot and a missing permission instead of failing', async () => {
    stubApi({
      '/api/v1/sources/datasets': problem(503, 'no_snapshot', 'Tahliliy snapshot yo‘q.'),
      '/api/v1/simulation/parameters': problem(403, 'forbidden', 'Ruxsat yo‘q.'),
    })
    const { unmount } = renderAt('/manbalar?tab=toplamlar')
    expect(await screen.findByText('Tahliliy snapshot hali qurilmagan')).toBeTruthy()
    unmount()
    renderAt('/manbalar?tab=metod')
    expect(await screen.findByText('Simulyatsiya parametrlari: ruxsat yo‘q')).toBeTruthy()
    expect(screen.getByText('Bu bo‘lim uchun “market.read” huquqi kerak.')).toBeTruthy()
  })
})
