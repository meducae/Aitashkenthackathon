// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { RATES, REQUIREMENTS, dataset, seriesResult } from '../goods/fixtures.test-helpers'
import { DATASETS, episode, signal } from '../uzex/fixtures.test-helpers'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { TopbarSlotContext } from '../../workspace/topbarSlot'
import MonitoringPage from './MonitoringPage'

// The 3D market map has its own tests (features/local/spatial); here its no-WebGL fallback would add a table and
// requests of its own to the page under test.
vi.mock('../local/spatial/LazyMonitoringMap3D', () => ({ LazyMonitoringMap3D: () => null }))
// The ticker is tested on its own; here only where it is placed.
vi.mock('../ticker/MarketTicker', () => ({
  MarketTickerStandalone: ({ placement = 'page' }: { placement?: string }) => <p data-testid={`ticker-${placement}`}>Bozor tikeri</p>,
}))
vi.mock('../local/spatial/WeekStrip', () => ({ default: () => null }))

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: ({ title }: { title: string }) => <div role="img" aria-label={title} />,
}))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  for (const p of ['signals.read', 'cases.read', 'sources.read']) permissions.add(p)
})
afterEach(() => vi.unstubAllGlobals())

type Handler = (url: URL) => { status?: number; body: unknown } | Promise<{ status?: number; body: unknown }>

function stubApi(handler: Handler) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      const { status = 200, body } = await handler(url)
      return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}

const page = <T,>(items: T[], total = items.length) => ({ items, total, limit: 15, offset: 0 })

const QUOTES = dataset({ dataset_id: 'uzex_weekly_quotes', label: 'UZEX haftalik kotirovkalari', freq: 'week', entity_level: 'product', product_keys: [{ product_key: 'sugar~11111111', label: 'Shakar' }], price_types: [{ price_type: 'exchange_quote', label_uz: 'Kotirovka', primary: true, geography: 'national' }] })
const NARXSTAT = dataset({
  dataset_id: 'narxstat_weekly',
  label: 'narx.stat.uz hudud narxlari',
  data_class: 'aggregated_observations',
  market_type: 'retail',
  entity_level: 'product',
  geography: 'region',
  freq: 'week',
  product_keys: [
    { product_key: 'apples~53b11850', label: 'Olma' },
    { product_key: 'sugar~25740219', label: 'Shakar', source_label: 'Шакар', label_basis: 'transliteration' },
  ],
  price_types: [{ price_type: 'average_market', label_uz: 'O‘rtacha bozor narxi', primary: true, geography: 'region' }],
})
const REGIONS = seriesResult({
  title_uz: 'Shakar: O‘rtacha bozor narxi, viloyatlar',
  context: { dataset_id: 'narxstat_weekly', dataset_label: 'narx.stat.uz hudud narxlari', provenance: 'aggregated_observations' },
  facts: [
    { name: 'period', label_uz: 'Davr', value: '2026-11-23', unit: null, exact: false, note: null },
    { name: 'previous_period', label_uz: 'Taqqoslash davri', value: '2026-11-16', unit: null, exact: false, note: null },
  ],
  tables: [
    {
      name: 'regions',
      title_uz: 'Shakar',
      columns: [
        { name: 'region_id', type: 'string', role: 'identifier', label_uz: 'Hudud kodi' },
        { name: 'region', type: 'string', role: 'dimension', label_uz: 'Hudud' },
        { name: 'value', type: 'decimal', role: 'measure', label_uz: 'O‘rtacha bozor narxi', unit: 'so‘m/t' },
        { name: 'change_pct', type: 'decimal', role: 'measure', label_uz: 'O‘zgarish, %', unit: '%' },
        { name: 'observations', type: 'integer', role: 'measure', label_uz: 'Kuzatuvlar' },
      ],
      rows: [['toshkent_shahri', 'Toshkent shahri', '15913135.7279', '-2.33', 1]],
      row_count: 1,
    },
  ],
})
const DATA_FRESHNESS = {
  snapshot_id: 'snp_1',
  contract_version: '2.4.0',
  built_at: '2026-12-03T01:38:30+05:00',
  as_of: '2026-12-03',
  classes: [],
  datasets: [
    { dataset_id: 'uzex_weekly_quotes', source_id: 'uzex', label: 'UZEX haftalik kotirovkalari', data_class: 'observed_public', rows: 10, freq: 'week', newest_obs_date: '2026-11-16', available_from: null, retrospective_basis: null, publication_lag_days: null, lag_kind: 'unknown', publication_basis: null, newest_receipt_at: null, age_days: 17, next_period_available_from: '2026-11-23', overdue: true },
    { dataset_id: 'narxstat_weekly', source_id: 'narxstat', label: 'narx.stat.uz hudud narxlari', data_class: 'aggregated_observations', rows: 10, freq: 'week', newest_obs_date: '2026-11-23', available_from: null, retrospective_basis: null, publication_lag_days: 7, lag_kind: 'stated', publication_basis: null, newest_receipt_at: null, age_days: 10, next_period_available_from: '2026-12-07', overdue: false },
    { dataset_id: 'cbu_rates', source_id: 'cbu', label: 'Markaziy bank kurslari', data_class: 'observed_public', rows: 10, freq: 'day', newest_obs_date: '2026-12-02', available_from: null, retrospective_basis: null, publication_lag_days: 0, lag_kind: 'stated', publication_basis: null, newest_receipt_at: null, age_days: 1, next_period_available_from: null, overdue: null },
  ],
}

const routes: Handler = (url) => {
  const p = url.pathname
  if (p.endsWith('/surveillance/datasets')) return { body: DATASETS }
  if (p.endsWith('/surveillance/signals')) {
    return url.searchParams.get('tier') === 'high'
      ? { body: page([signal({ id: 'h1', title: 'Ketma-ket o‘sish', priority_tier: 'high' })], 3) }
      : { body: page([signal(), signal({ id: 's2', signal_key: 'product:sugar:2024-01-05', entity_id: null, title: 'Mahsulot bo‘yicha o‘sish' })], 40) }
  }
  if (p.endsWith('/surveillance/price-episodes')) return { body: page([episode({ status: 'ongoing', cumulative_pct: 3.1 })]) }
  if (p.endsWith('/surveillance/runs')) {
    return {
      body: [
        { id: 'r1', dataset_id: url.searchParams.get('dataset_id'), status: 'succeeded', snapshot_id: 's', rule_versions: { sudden_increase: 'v1' }, counts: {}, started_at: '2024-03-11T08:00:00Z', finished_at: '2024-03-11T08:01:00Z' },
      ],
    }
  }
  if (p.endsWith('/observations/datasets')) {
    // The catalogue (no product filter) and a product's datasets (ProductDynamics) come from the same endpoint.
    return { body: url.searchParams.get('product_id') ? [QUOTES, NARXSTAT] : [QUOTES, NARXSTAT] }
  }
  if (p.endsWith('/surveillance/events')) return { body: { items: [], total: 0, limit: 5, offset: 0 } }
  if (p.endsWith('/surveillance/movers')) {
    return {
      body: {
        dataset_id: url.searchParams.get('dataset_id'),
        data_class: 'observed_public',
        as_of: '2026-12-02',
        scope: 'all',
        scope_label: 'Barcha birja shartnomalari',
        scope_basis: 'Joriy oynadagi barcha shartnomalar',
        window: { from_date: null, to_date: null, basis: 'Oxirgi ikki savdo kuni' },
        ranked: 0,
        left_out: 0,
        guarded: 0,
        rises: [],
        falls: [],
      },
    }
  }
  if (p.endsWith('/surveillance/summary')) {
    const basket = url.searchParams.get('scope') === 'social_basket'
    return {
      body: {
        dataset_id: url.searchParams.get('dataset_id'),
        data_class: 'observed_public',
        snapshot_id: 'snp_1',
        run_id: 'run_1',
        as_of: '2026-12-02',
        scope: basket ? 'social_basket' : 'all',
        scope_label: basket ? 'Ijtimoiy savat' : 'Barcha birja shartnomalari',
        scope_basis: basket ? 'VMQ-716, 1-ilova: muhim tovarlar reyestri' : 'Joriy oynadagi barcha shartnomalar',
        products: basket ? 4 : 30,
        series: basket ? 12 : 554,
        counts: [
          { key: 'events_open', label: 'Ochiq hodisalar', unit: 'event', value: basket ? 2 : 9 },
          { key: 'data_limits', label: 'Maʼlumot cheklovlari', unit: 'row', value: basket ? 40 : 498 },
        ],
      },
    }
  }
  if (p.endsWith('/observations/regions')) return { body: REGIONS }
  if (p.endsWith('/observations/series')) return { body: seriesResult() }
  if (p.endsWith('/sources/data-freshness')) return { body: DATA_FRESHNESS }
  if (p.endsWith('/cases')) {
    return url.searchParams.has('signal_key')
      ? { body: { items: [{ id: 'c-open', status: 'open', matched_signal_keys: url.searchParams.getAll('signal_key').slice(0, 1) }], total: 1, limit: 200, offset: 0 } }
      : { body: { items: [], total: 2, limit: 1, offset: 0 } }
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

/** The current query string, for links the page rewrites. */
function Where() {
  return <output data-testid="where">{useLocation().search}</output>
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <MonitoringPage />
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const plain = (s: string | null) => (s ?? '').replace(/ | /g, ' ')

describe('MonitoringPage', () => {
  it('lays out the command center: key figures, the regional map and series, surveillance, economy and freshness', async () => {
    const calls = stubApi(routes)
    renderAt('/monitoring')
    expect(screen.getByRole('heading', { level: 1, name: 'Monitoring markazi' })).toBeTruthy()

    // Key figures: each read from its service's page total, the overdue sources named.
    const strip = screen.getByLabelText('Monitoring holati')
    expect(within(strip).getAllByRole('term').map((t) => t.textContent)).toEqual([
      'Yuqori ustuvorlikdagi signallar',
      'Davom etayotgan o‘sish epizodlari',
      'Ochiq tekshiruvlar',
      'Kechikkan manbalar',
    ])
    // The high tier's count from its own one-row page (the unfiltered signal total is never shown, directive 12 §5.1).
    await waitFor(() => expect(within(strip).getByText('3')).toBeTruthy())
    const high = calls.find((u) => u.pathname.endsWith('/surveillance/signals') && u.searchParams.get('tier') === 'high')!
    expect(high.searchParams.get('limit')).toBe('1')
    expect(within(strip).getByText('2')).toBeTruthy()
    expect(within(strip).getByText('UZEX haftalik kotirovkalari')).toBeTruthy()
    expect(plain(within(strip).getByText(/jadvalli/).textContent)).toBe('/ 2 jadvalli')
    const openCount = calls.find((u) => u.pathname.endsWith('/cases') && !u.searchParams.has('signal_key'))!
    expect(openCount.searchParams.getAll('status')).toEqual(['open', 'in_review', 'awaiting_evidence', 'escalated'])

    // The regional map: the observed regional dataset, its sugar key by default, the region's price per region.
    const map = await screen.findByRole('region', { name: 'Hududlar bo‘yicha narx: Shakar' })
    const regionsCall = calls.find((u) => u.pathname.endsWith('/observations/regions'))!
    expect(Object.fromEntries(regionsCall.searchParams)).toEqual({ dataset_id: 'narxstat_weekly', product_key: 'sugar~25740219', price_type: 'average_market' })
    expect(await within(map).findByText('Toshkent shahri')).toBeTruthy()
    expect(within(map).getByText(/manbada: «Шакар»/)).toBeTruthy()
    // The product's series on each market side, each in its own card.
    expect(screen.getByRole('region', { name: 'Narx dinamikasi: Shakar' })).toBeTruthy()
    await waitFor(() => expect(calls.some((u) => u.pathname.endsWith('/observations/datasets') && u.searchParams.get('product_id') === 'sugar')).toBe(true))


    const episodes = await screen.findByRole('table', { name: 'Davom etayotgan o‘sish epizodlari' })
    expect(screen.getByText(/Holat: .*maʼlumot oxiri/)).toBeTruthy()
    expect(plain(within(episodes).getByText(/3,10/).textContent)).toBe('+3,10%')
    expect(calls.find((u) => u.pathname.endsWith('/price-episodes'))?.searchParams.get('status')).toBe('ongoing')

    // The leads: the service's first page in priority order (any tier), each linked to its series on /uzex; a lead
    // without a seller has no series to open. One with an open case links to it (one batched lookup for the list).
    const leads = screen.getByRole('region', { name: 'Tekshiruv ustuvorliklari' })
    expect((await within(leads).findByRole('link', { name: /^Keskin narx o‘sishi, minimal narx \+6,93% .* — Korxona E1/ })).getAttribute('href')).toBe(
      '/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&date=2024-01-05',
    )
    // The product-level signal (no enterprise) is its composed line, shown without a link.
    expect(within(leads).getAllByText(/^Keskin narx o‘sishi, minimal narx \+6,93%/).some((el) => el.closest('a') === null)).toBe(true)
    expect(within(leads).getByRole('link', { name: 'Barchasi (40)' }).getAttribute('href')).toMatch(/^\/uzex/)
    const leadsCall = calls.find((u) => u.pathname.endsWith('/surveillance/signals') && !u.searchParams.has('tier'))!
    expect(leadsCall.searchParams.get('limit')).toBe('5')
    expect((await within(leads).findByRole('link', { name: 'Ochiq tekshiruv' })).getAttribute('href')).toBe('/tekshiruvlar/c-open')
    expect(within(leads).getByText(/tartib, ehtimollik emas/)).toBeTruthy()

    expect(plain((await screen.findByText(/12 861,45/)).textContent)).toMatch(/^12 861,45 so‘m/)
    expect(plain(screen.getByText(/% yillik/).textContent)).toBe('13,50% yillik')
    expect(await screen.findByText(/30 kunlik keskin o‘sish chegarasi \(Nizom, 3-band\)/)).toBeTruthy()

    const freshness = await screen.findByRole('table', { name: 'Maʼlumot yangiligi' })
    expect(within(freshness).getByText('Kechikmoqda')).toBeTruthy()
    expect(within(freshness).getByText('O‘z vaqtida')).toBeTruthy()
    expect(within(freshness).getByText('Jadval belgilanmagan')).toBeTruthy()
    // Observed surveillance data is shown as real: no demo badge anywhere.
    expect(screen.queryByText('Namuna maʼlumot')).toBeNull()
  })

  it('opens with a focus row: the first ongoing episodes and leads as compact cards linking to their series', async () => {
    stubApi(routes)
    renderAt('/monitoring')
    const focus = await screen.findByRole('region', { name: 'Diqqat markazida' })
    expect((await within(focus).findByRole('link', { name: 'Korxona E1' })).getAttribute('href')).toMatch(/^\/uzex\/E1\?/)
    expect(plain(within(focus).getByText(/^Jami R /).textContent)).toBe('Jami R +3,10%')
    expect((await within(focus).findByRole('link', { name: /^Keskin narx o‘sishi, minimal narx \+6,93% .* — Korxona E1/ })).getAttribute('href')).toBe(
      '/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&date=2024-01-05',
    )
    // A lead without a seller has no series to open.
    // The product-level signal (no enterprise) is its composed line, shown without a link.
    expect(within(focus).getAllByText(/^Keskin narx o‘sishi, minimal narx \+6,93%/).some((el) => el.closest('a') === null)).toBe(true)
    // Each surveillance figure names its source; observed data carries no demo badge.
    expect(within(screen.getByLabelText('Monitoring holati')).getAllByText(/^Manba: /)).toHaveLength(2)
    expect(within(focus).queryByText('Namuna maʼlumot')).toBeNull()
  })

  it('opens the market panels on the product in the URL', async () => {
    const calls = stubApi(routes)
    renderAt('/monitoring?product=apples~53b11850')
    expect(await screen.findByRole('region', { name: 'Hududlar bo‘yicha narx: Olma' })).toBeTruthy()
    await waitFor(() =>
      expect(calls.find((u) => u.pathname.endsWith('/observations/regions'))?.searchParams.get('product_key')).toBe('apples~53b11850'),
    )
  })

  it('rewrites a link to a product the dataset does not have to the product shown, and says so', async () => {
    const calls = stubApi(routes)
    renderAt('/monitoring?product=beef~00000000')
    const map = await screen.findByRole('region', { name: 'Hududlar bo‘yicha narx: Shakar' })
    expect(within(map).getByText('Havoladagi mahsulot bu to‘plamda yo‘q')).toBeTruthy()
    expect(plain(within(map).getByText(/o‘rniga Shakar ko‘rsatilmoqda/).textContent)).toBe(
      'beef~00000000 o‘rniga Shakar ko‘rsatilmoqda; havola shunga yangilandi.',
    )
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('?product_key=sugar%7E25740219'))
    // The notice stays after the rewrite; only the shown product is ever requested.
    expect(within(map).getByText('Havoladagi mahsulot bu to‘plamda yo‘q')).toBeTruthy()
    const keys = calls.filter((u) => u.pathname.endsWith('/observations/regions')).map((u) => u.searchParams.get('product_key'))
    expect(new Set(keys)).toEqual(new Set(['sugar~25740219']))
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

  it('asks no service the user may not read', async () => {
    permissions.clear()
    const calls = stubApi(routes)
    renderAt('/monitoring')
    expect(await screen.findByText('Signallarni ko‘rish uchun ruxsat kerak')).toBeTruthy()
    await screen.findByRole('table', { name: 'Davom etayotgan o‘sish epizodlari' })
    expect(within(screen.getByLabelText('Monitoring holati')).getAllByRole('term').map((t) => t.textContent)).toEqual(['Davom etayotgan o‘sish epizodlari'])
    expect(calls.some((u) => u.pathname.endsWith('/surveillance/signals'))).toBe(false)
    expect(calls.some((u) => u.pathname.endsWith('/cases'))).toBe(false)
    expect(calls.some((u) => u.pathname.endsWith('/sources/data-freshness'))).toBe(false)
    expect(screen.queryByRole('region', { name: 'Maʼlumot yangiligi va sinflari' })).toBeNull()
  })

  it('runs the surveillance panels on the synthetic sample as labelled demo data when no observed data exists', async () => {
    const calls = stubApi((url) =>
      url.pathname.endsWith('/surveillance/datasets') ? { body: DATASETS.filter((d) => d.data_class === 'synthetic_evaluation') } : routes(url),
    )
    renderAt('/monitoring')
    const episodes = await screen.findByRole('region', { name: 'Davom etayotgan o‘sish epizodlari' })
    expect(within(episodes).getByText('Namuna maʼlumot')).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Tekshiruv ustuvorliklari' })).getByText('Namuna maʼlumot')).toBeTruthy()
    // The key figures read from the sample carry the badge; the real ones do not.
    const strip = screen.getByLabelText('Monitoring holati')
    const cell = (term: string) => within(strip).getByText(term).parentElement!
    expect(within(cell('Davom etayotgan o‘sish epizodlari')).getByText('Namuna maʼlumot')).toBeTruthy()
    expect(within(cell('Ochiq tekshiruvlar')).queryByText('Namuna maʼlumot')).toBeNull()
    // The market panels stay on observed data, without the badge.
    const map = await screen.findByRole('region', { name: 'Hududlar bo‘yicha narx: Shakar' })
    expect(within(map).queryByText('Namuna maʼlumot')).toBeNull()
    await waitFor(() =>
      expect(calls.find((u) => u.pathname.endsWith('/price-episodes'))?.searchParams.get('dataset_id')).toBe('uzex_registry_sample'),
    )
    // Links into /uzex keep the sample's evaluation mode.
    expect(await within(episodes).findByRole('link', { name: 'UZEX kuzatuvi' })).toHaveProperty('href', expect.stringMatching(/eval=1$/))
  })

  it('uses the synthetic sample on purpose with eval=1, with its demo badge', async () => {
    const calls = stubApi(routes)
    renderAt('/monitoring?eval=1')
    expect(await screen.findAllByText('Namuna maʼlumot')).not.toHaveLength(0)
    await waitFor(() =>
      expect(calls.find((u) => u.pathname.endsWith('/price-episodes'))?.searchParams.get('dataset_id')).toBe('uzex_registry_sample'),
    )
  })

  it('keeps a sample-mode link after its legacy keys are migrated (the map used to drop it): the sample, still labelled', async () => {
    const calls = stubApi(routes)
    renderAt('/monitoring?dataset=uzex_registry_sample&eval=1')
    // The terminal state rewrites the legacy keys; the page reads the rewritten ones as the same selection.
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('?dataset_id=uzex_registry_sample&origin=synthetic'))
    expect(await screen.findAllByText('Namuna maʼlumot')).not.toHaveLength(0)
    await waitFor(() =>
      expect(calls.filter((u) => u.pathname.endsWith('/price-episodes')).at(-1)?.searchParams.get('dataset_id')).toBe('uzex_registry_sample'),
    )
    expect(calls.some((u) => u.pathname.endsWith('/price-episodes') && u.searchParams.get('dataset_id') === 'uzex_sugar')).toBe(false)
  })

  it('opens map-first: the selection, then the map with the investigation queue beside it, and the rest under «Batafsil»', async () => {
    stubApi(routes)
    renderAt('/monitoring')
    const map = await screen.findByRole('region', { name: 'Hududlar xaritasi' })
    const queue = await screen.findByRole('region', { name: 'Tekshiruv navbati' })
    const details = screen.getByRole('region', { name: 'Batafsil' })
    // The rule signals with their cases stay under «Batafsil».
    expect(details.contains(await screen.findByRole('region', { name: 'Tekshiruv ustuvorliklari' }))).toBe(true)
    const selection = screen.getByRole('group', { name: 'Tanlov' })
    const before = (a: Element, b: Element) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)
    expect(before(selection, map)).toBe(true)
    expect(before(map, queue) && !details.contains(queue)).toBe(true)
    expect(before(queue, details)).toBe(true)
    // The market panels, the market watch and the episodes sit under «Batafsil».
    expect(details.contains(await screen.findByRole('region', { name: 'Hududlar bo‘yicha narx: Shakar' }))).toBe(true)
    expect(details.contains(screen.getByRole('region', { name: 'Davom etayotgan o‘sish epizodlari' }))).toBe(true)
  })

  it('chooses the product and the region in the selection row, into the shared state the map and panels read', async () => {
    const user = userEvent.setup()
    const calls = stubApi(routes)
    renderAt('/monitoring')
    const selection = await screen.findByRole('group', { name: 'Tanlov' })
    await user.click(within(selection).getByRole('button', { name: /Mahsulot/ }))
    await user.click(await screen.findByRole('option', { name: 'Olma' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('?product_key=apples%7E53b11850'))
    await waitFor(() =>
      expect(calls.filter((u) => u.pathname.endsWith('/observations/regions')).at(-1)?.searchParams.get('product_key')).toBe('apples~53b11850'),
    )
    await user.click(within(selection).getByRole('button', { name: /Hudud/ }))
    await user.click(await screen.findByRole('option', { name: 'Toshkent shahri' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('?product_key=apples%7E53b11850&region=1726'))
    // The chosen series opens in the price terminal with its region (directive 14 §9).
    const href = new URL(within(selection).getByRole('link', { name: 'Narx terminalida ochish' }).getAttribute('href')!, 'http://x')
    expect(href.pathname).toBe('/grafik')
    expect(Object.fromEntries(href.searchParams)).toEqual({
      product_key: 'apples~53b11850',
      region: '1726',
      dataset_id: 'narxstat_weekly',
      price_type: 'average_market',
    })
  })

  it('states the main observation for the chosen region: its value and unit, the change, cadence, date and source', async () => {
    stubApi(routes)
    renderAt('/monitoring?region=1726')
    const obs = await screen.findByRole('region', { name: 'Asosiy kuzatuv' })
    const text = plain(obs.textContent ?? '')
    expect(text).toContain('Shakar · Toshkent shahri')
    expect(text).toMatch(/15 913 136 so‘m\/t/)
    expect(text).toContain('16.11.2026 ga nisbatan')
    expect(text).toContain('Haftalik · 23 noy · ')
  })

  it('never shows the previous product’s value under the new name while the new one loads', async () => {
    const user = userEvent.setup()
    let release!: () => void
    const held = new Promise<void>((resolve) => {
      release = resolve
    })
    stubApi(async (url) => {
      if (url.pathname.endsWith('/observations/regions') && url.searchParams.get('product_key') === 'apples~53b11850') await held
      return routes(url)
    })
    renderAt('/monitoring?region=1726')
    expect(await screen.findByRole('region', { name: 'Asosiy kuzatuv' })).toBeTruthy()
    const selection = screen.getByRole('group', { name: 'Tanlov' })
    await user.click(within(selection).getByRole('button', { name: /Mahsulot/ }))
    await user.click(await screen.findByRole('option', { name: 'Olma' }))
    // The old figure is gone while the new product loads; only a labelled skeleton stands in.
    expect(await screen.findByRole('status', { name: 'Olma: kuzatuv yuklanmoqda' })).toBeTruthy()
    expect(screen.queryByRole('region', { name: 'Asosiy kuzatuv' })).toBeNull()
    release()
    const obs = await screen.findByRole('region', { name: 'Asosiy kuzatuv' })
    expect(plain(obs.textContent ?? '')).toContain('Olma · Toshkent shahri')
  })

  it('never carries another context’s keys to the price terminal: the sample mode or an enterprise stay behind', async () => {
    stubApi(routes)
    renderAt('/monitoring?eval=1&entity=E1')
    const link = await within(await screen.findByRole('group', { name: 'Tanlov' })).findByRole('link', { name: 'Narx terminalida ochish' })
    const params = new URL(link.getAttribute('href')!, 'http://x').searchParams
    expect(params.get('product_key')).toBe('sugar~25740219')
    expect(params.has('origin')).toBe(false)
    expect(params.has('entity')).toBe(false)
  })

  it('states the scope’s counts with their units under the map, and the scope chosen there drives the counts and the queue', async () => {
    const user = userEvent.setup()
    const calls = stubApi(routes)
    renderAt('/monitoring')
    const line = await screen.findByRole('region', { name: 'Qamrov' })
    await waitFor(() => expect(plain(line.textContent ?? '')).toContain('Ochiq hodisalar9 hodisa'))
    expect(plain(line.textContent ?? '')).toContain('Maʼlumot cheklovlari498 qator')
    expect(plain(line.textContent ?? '')).toContain('Barcha birja shartnomalari: Joriy oynadagi barcha shartnomalar · 02.12.2026 holatiga')
    expect(within(line).getByRole('button', { name: 'Barcha birja shartnomalari' }).getAttribute('aria-pressed')).toBe('true')
    await user.click(within(line).getByRole('button', { name: 'Ijtimoiy savat' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toContain('scope=social_basket'))
    await waitFor(() => expect(plain(line.textContent ?? '')).toContain('Ochiq hodisalar2 hodisa'))
    const last = (path: string) => calls.filter((u) => u.pathname.endsWith(path)).at(-1)!
    expect(last('/surveillance/summary').searchParams.get('scope')).toBe('social_basket')
    await waitFor(() => expect(last('/surveillance/events').searchParams.get('scope')).toBe('social_basket'))
    expect(screen.queryByText(/Jami signallar/)).toBeNull()
  })

  it('puts the market ticker in the shell’s top bar, and keeps a copy under it for phones (the user’s order)', async () => {
    stubApi(routes)
    const slot = document.createElement('div')
    document.body.append(slot)
    try {
      const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
      render(
        <QueryClientProvider client={client}>
          <TopbarSlotContext.Provider value={slot}>
            <MemoryRouter initialEntries={['/monitoring']}>
              <MonitoringPage />
            </MemoryRouter>
          </TopbarSlotContext.Provider>
        </QueryClientProvider>,
      )
      await waitFor(() => expect(slot.querySelector('[data-testid="ticker-topbar"]')).not.toBeNull())
      // The page's own copy is the phones' (its wrapper hides it from 768 px up).
      expect(await screen.findByTestId('ticker-page')).toBeTruthy()
    } finally {
      slot.remove()
    }
  })

  it('shows the administrator a calm note instead of a 403 card: no queue or summary request without signals.read', async () => {
    permissions.delete('signals.read')
    const calls = stubApi(routes)
    renderAt('/monitoring')
    const queue = await screen.findByRole('region', { name: 'Tekshiruv navbati' })
    expect(within(queue).getByText('Signallar navbati Tahlilchi, Tergovchi va Nazoratchi rollari uchun.')).toBeTruthy()
    const line = await screen.findByRole('region', { name: 'Qamrov' })
    expect(within(line).getByText('Qamrov hisoblari Tahlilchi, Tergovchi va Nazoratchi rollari uchun.')).toBeTruthy()
    expect(screen.queryByText(/ruxsatingiz yo‘q/)).toBeNull()
    // The exchange movers need market data only, and are still asked.
    await waitFor(() => expect(calls.some((u) => u.pathname.endsWith('/surveillance/movers'))).toBe(true))
    expect(calls.some((u) => /\/surveillance\/(events|summary)$/.test(u.pathname))).toBe(false)
  })

  it('never shows the previous dataset’s rows or totals as the next one’s while it loads', async () => {
    const user = userEvent.setup()
    const cement = { ...DATASETS.find((d) => d.dataset_id === 'uzex_sugar')!, dataset_id: 'uzex_cement', label: 'Sement savdolari' }
    let release!: () => void
    const held = new Promise<void>((resolve) => {
      release = resolve
    })
    stubApi(async (url) => {
      if (url.pathname.endsWith('/surveillance/datasets')) return { body: [...DATASETS, cement] }
      if (url.searchParams.get('dataset_id') === 'uzex_cement' && /(price-episodes|signals)$/.test(url.pathname)) {
        await held
        return { body: page([]) }
      }
      return routes(url)
    })
    renderAt('/monitoring')
    expect(await screen.findByRole('table', { name: 'Davom etayotgan o‘sish epizodlari' })).toBeTruthy()

    await user.click(screen.getByRole('button', { name: /Kuzatuv to‘plami/ }))
    await user.click(await screen.findByRole('option', { name: 'Sement savdolari' }))
    // While the cement pages load, the sugar rows, leads and totals are gone, not relabelled.
    await waitFor(() => expect(screen.queryByRole('table', { name: 'Davom etayotgan o‘sish epizodlari' })).toBeNull())
    expect(screen.queryByRole('list', { name: 'Ustuvor signallar' })).toBeNull()

    release()
    expect(await screen.findByText('Maʼlumot oxirida davom etayotgan o‘sish epizodi yo‘q.')).toBeTruthy()
    expect(await screen.findByText('Bu to‘plamda kuzatuv qoidalari signal aniqlamagan.')).toBeTruthy()
  })

  it('says why the regional map was not computed, from the service', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/observations/regions')
        ? { body: { ...REGIONS, tables: [], eligibility: { eligible: false, reasons: ['Bu tovar hududlar bo‘yicha eʼlon qilinmagan.'] } } }
        : routes(url),
    )
    renderAt('/monitoring')
    const map = await screen.findByRole('region', { name: 'Hududlar bo‘yicha narx: Shakar' })
    expect(await within(map).findByText('Bu tovar uchun hududlar xaritasi hisoblanmadi')).toBeTruthy()
    expect(within(map).getByText('Bu tovar hududlar bo‘yicha eʼlon qilinmagan.')).toBeTruthy()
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

  it('shows the labelled empty state when the snapshot has no exchange rate data (an empty database)', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/observations/factors')
        ? { status: 422, body: { title: 'Ma’lumot', status: 422, detail: 'Bu omil uchun kuzatilgan rasmiy manba yo‘q: usd_uzs', code: 'no_observed_factor_source' } }
        : routes(url),
    )
    renderAt('/monitoring')
    expect(await screen.findByText(/kunda kurs kuzatuvi yo‘q\./)).toBeTruthy()
    expect(screen.queryByText('Kurs yuklanmadi')).toBeNull()
  })

  it('shows a panel error without breaking the rest of the page', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/price-episodes')
        ? { status: 500, body: { title: 'Xato', status: 500, detail: 'Snapshot topilmadi', code: 'snapshot_missing' } }
        : routes(url),
    )
    renderAt('/monitoring')
    expect(await screen.findByText('Epizodlar yuklanmadi')).toBeTruthy()
    expect(await screen.findByRole('list', { name: 'Ustuvor signallar' })).toBeTruthy()
    expect(await screen.findByRole('region', { name: 'Hududlar bo‘yicha narx: Shakar' })).toBeTruthy()
  })
  it('labels the open-case figure from each case: the sample badge when every case is the organizer’s, a note when some are', async () => {
    const withCases = (items: { demo: boolean }[]) =>
      stubApi((url) =>
        url.pathname.endsWith('/cases') && !url.searchParams.has('signal_key')
          ? { body: { items, total: items.length, limit: 200, offset: 0 } }
          : routes(url),
      )
    const strip = async () => {
      const s = await screen.findByLabelText('Monitoring holati')
      return within(s).getByText('Ochiq tekshiruvlar').parentElement!
    }
    const calls = withCases([{ demo: true }, { demo: true }, { demo: true }])
    const first = renderAt('/monitoring')
    await waitFor(async () => expect(within(await strip()).getByText('Namuna maʼlumot')).toBeTruthy())
    expect(calls.find((u) => u.pathname.endsWith('/cases') && !u.searchParams.has('signal_key'))!.searchParams.get('limit')).toBe('200')
    first.unmount()
    vi.unstubAllGlobals()

    withCases([{ demo: true }, { demo: false }])
    renderAt('/monitoring')
    await waitFor(async () => expect(within(await strip()).getByText(/1 tasi namuna maʼlumot/)).toBeTruthy())
    expect(within(await strip()).queryByText('Namuna maʼlumot')).toBeNull()
  })
})
