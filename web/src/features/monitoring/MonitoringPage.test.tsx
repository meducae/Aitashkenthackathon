// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { RATES, REQUIREMENTS, seriesResult } from '../goods/fixtures.test-helpers'
import { DATASETS, episode, signal } from '../uzex/fixtures.test-helpers'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import MonitoringPage from './MonitoringPage'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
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

const page = <T,>(items: T[], total = items.length) => ({ items, total, limit: 15, offset: 0 })

const routes: Handler = (url) => {
  const p = url.pathname
  if (p.endsWith('/surveillance/datasets')) return { body: DATASETS }
  if (p.endsWith('/surveillance/signals')) {
    return url.searchParams.get('tier') === 'high'
      ? { body: page([signal({ id: 'h1', title: 'Ketma-ket o‘sish', priority_tier: 'high' })]) }
      : { body: page([signal(), signal({ id: 's2', entity_id: null, title: 'Mahsulot bo‘yicha o‘sish' })], 40) }
  }
  if (p.endsWith('/surveillance/price-episodes')) return { body: page([episode({ status: 'ongoing', cumulative_pct: 3.1 })]) }
  if (p.endsWith('/surveillance/runs')) {
    return {
      body: [
        { id: 'r1', dataset_id: url.searchParams.get('dataset_id'), status: 'succeeded', snapshot_id: 's', rule_versions: { sudden_increase: 'v1' }, counts: {}, started_at: '2024-03-11T08:00:00Z', finished_at: '2024-03-11T08:01:00Z' },
      ],
    }
  }
  if (p.endsWith('/observations/factors')) {
    return {
      body: seriesResult({
        title_uz: 'USD/UZS rasmiy kursi',
        context: { dataset_id: 'cbu_rates', dataset_label: 'Markaziy bank kurslari', provenance: 'observed_public' },
        tables: [
          {
            name: 'series',
            title_uz: 'Kurs',
            columns: [
              { name: 'period', type: 'date', role: 'dimension', label_uz: 'Sana' },
              { name: 'value', type: 'decimal', role: 'measure', label_uz: 'Kurs', unit: 'so‘m' },
            ],
            rows: [
              ['2026-11-30', '12850.10'],
              ['2026-12-01', '12861.45'],
            ],
            row_count: 2,
          },
        ],
      }),
    }
  }
  if (p.endsWith('/regulatory/reference-rates')) return { body: RATES }
  if (p.endsWith('/regulatory/requirements')) return { body: REQUIREMENTS }
  return { status: 404, body: { title: 'Not found', status: 404, detail: p, code: 'not_found' } }
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <MonitoringPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const plain = (s: string | null) => (s ?? '').replace(/ | /g, ' ')

describe('MonitoringPage', () => {
  it('shows recent events, ongoing episodes, leads, the economic context and freshness for the observed dataset', async () => {
    const calls = stubApi(routes)
    renderAt('/monitoring')
    const events = await screen.findByRole('table', { name: 'So‘nggi narx hodisalari' })
    expect(within(events).getByRole('link', { name: 'Keskin kunlik o‘sish' }).getAttribute('href')).toBe(
      '/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&date=2024-01-05',
    )
    // A signal without an enterprise series is listed without a link.
    expect(within(events).getByText('Mahsulot bo‘yicha o‘sish').closest('a')).toBeNull()
    expect(screen.getByText(/2 \/ 40 ko‘rsatilgan/)).toBeTruthy()

    const episodes = await screen.findByRole('table', { name: 'Davom etayotgan o‘sish epizodlari' })
    // Ongoing means not closed by the end of the data: the panel states that date.
    expect(screen.getByText(/Holat: .*maʼlumot oxiri/)).toBeTruthy()
    expect(plain(within(episodes).getByText(/3,10/).textContent)).toBe('+3,10%')
    expect(calls.find((u) => u.pathname.endsWith('/price-episodes'))?.searchParams.get('status')).toBe('ongoing')

    expect(await screen.findByRole('link', { name: 'Ketma-ket o‘sish' })).toBeTruthy()
    expect(screen.getByText(/tartib, ehtimollik emas/)).toBeTruthy()

    expect(plain((await screen.findByText(/12 861,45/)).textContent)).toMatch(/^12 861,45 so‘m/)
    expect(screen.getByRole('img', { name: /USD\/UZS rasmiy kursi/ })).toBeTruthy()
    expect(plain(screen.getByText(/% yillik/).textContent)).toBe('13,50% yillik')
    // The window and clause of the sharp-increase rule come from the stored requirement, not from the client.
    expect(await screen.findByText(/30 kunlik keskin o‘sish chegarasi \(Nizom, 3-band\)/)).toBeTruthy()

    const freshness = await screen.findByRole('table', { name: 'Maʼlumot yangiligi' })
    expect(within(freshness).getByText('Hisoblangan')).toBeTruthy()
    // Observed mode lists the observed dataset only, never the synthetic sample.
    expect(within(freshness).queryByText(/namuna/i)).toBeNull()
    expect(calls.filter((u) => u.pathname.endsWith('/surveillance/runs')).map((u) => u.searchParams.get('dataset_id'))).toEqual(['uzex_sugar'])
  })

  it('flags a stale source: its open episodes are its last state, each R with its date and a link to its evidence', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/sources/freshness')
        ? {
            body: [
              {
                source_id: 'uzex_sugar', expected_cadence: 'P1D', status: 'stale', last_received_at: null, last_success_at: null,
                data_coverage_end: '2024-12-31', age_days: 700, note: 'Oxirgi kuzatuv 2024-12-31; kutilgan davriylik P1D.',
              },
            ],
          }
        : routes(url),
    )
    renderAt('/monitoring')
    expect(await screen.findByText('Maʼlumot eskirgan')).toBeTruthy()
    expect(screen.getByText(/Oxirgi kuzatuv 2024-12-31; kutilgan davriylik P1D\./)).toBeTruthy()
    expect(await screen.findByRole('heading', { name: 'Maʼlumot oxirida ochiq qolgan o‘sish epizodlari' })).toBeTruthy()
    const r = await screen.findByRole('link', { name: /Jami R .*manba dalillari/ })
    expect(r.getAttribute('href')).toMatch(/#dalil$/)
    expect(screen.getAllByText('eskirgan').length).toBeGreaterThan(0)
  })

  it('does not call the signals API without signals.read', async () => {
    permissions.clear()
    const calls = stubApi(routes)
    renderAt('/monitoring')
    expect(await screen.findByText('Signallarni ko‘rish uchun ruxsat kerak')).toBeTruthy()
    await screen.findByRole('table', { name: 'Davom etayotgan o‘sish epizodlari' })
    expect(calls.some((u) => u.pathname.endsWith('/surveillance/signals'))).toBe(false)
  })

  it('uses the synthetic sample only in synthetic evaluation mode, with its label', async () => {
    const calls = stubApi(routes)
    renderAt('/monitoring?eval=1')
    expect(await screen.findByText('Sintetik baholash — tashkilotchi namunasi')).toBeTruthy()
    await waitFor(() =>
      expect(calls.find((u) => u.pathname.endsWith('/price-episodes'))?.searchParams.get('dataset_id')).toBe('uzex_registry_sample'),
    )
  })

  it('says the snapshot is not built yet instead of showing an error', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/surveillance/datasets')
        ? { status: 503, body: { title: 'Xizmat', status: 503, detail: 'Snapshot qurilmagan.', code: 'no_snapshot' } }
        : routes(url),
    )
    renderAt('/monitoring')
    expect(await screen.findByText('Tahliliy snapshot hali qurilmagan')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'CSV faylni tekshirish' }).getAttribute('href')).toBe('/uzex?tab=csv')
  })

  it('shows an empty state before any dataset is loaded and a panel error without breaking the page', async () => {
    stubApi((url) => (url.pathname.endsWith('/surveillance/datasets') ? { body: [] } : routes(url)))
    const first = renderAt('/monitoring')
    // Says what is missing (daily exchange surveillance), not that no prices exist, and where the other prices are.
    expect(await screen.findByText('Kunlik birja kuzatuvi hali yo‘q')).toBeTruthy()
    expect(screen.getByRole('link', { name: /Muhim tovarlarga o‘tish/ }).getAttribute('href')).toBe('/tovarlar')
    first.unmount()

    stubApi((url) =>
      url.pathname.endsWith('/price-episodes')
        ? { status: 500, body: { title: 'Xato', status: 500, detail: 'Snapshot topilmadi', code: 'snapshot_missing' } }
        : routes(url),
    )
    renderAt('/monitoring')
    expect(await screen.findByText('Epizodlar yuklanmadi')).toBeTruthy()
    expect(await screen.findByRole('table', { name: 'So‘nggi narx hodisalari' })).toBeTruthy()
  })
})
