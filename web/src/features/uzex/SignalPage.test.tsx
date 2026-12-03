// @vitest-environment jsdom
/**
 * The UZEX signal and evidence page (directive 12 §3) on its regression example: contract 424896, 16→17.11.2026.
 * Prices and percentages are the recorded ones; the source page entry is surveillance's own output for this contract
 * (sources.page_for, test_surveillance_source_pages.py).
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { ToastProvider } from '../../design-system/components'
import { enterpriseSeries, episode, signal } from './fixtures.test-helpers'
import SeriesPage from './SeriesPage'
import { installLayoutStubs } from './testEnv.test-helpers'
import type { EnterpriseSeries, Episode, MatrixCell, SourcePage, SurveillanceDataset } from './types'

vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: () => true }) }))
const priceCharts = vi.hoisted(() => [] as Record<string, unknown>[])
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: (props: { title: string } & Record<string, unknown>) => {
    priceCharts.push(props)
    return <div role="img" aria-label={props.title} />
  },
}))

beforeAll(() => installLayoutStubs())
afterEach(() => vi.unstubAllGlobals())

const SLOW = 5000
const ENTITY = 'TRIMARD BIZNES'
const PRODUCT = 'lpg~1d230f7a'
const PAGE = 'https://uzex.uz/home/monitoring?contractid=424896&start=2026-11-13&end=2026-11-18'
const PATH = `/uzex/${encodeURIComponent(ENTITY)}?dataset=uzex_monitoring&product=${encodeURIComponent(PRODUCT)}&price_type=range_max&date=2026-11-17`

const DATASET: SurveillanceDataset = {
  dataset_id: 'uzex_monitoring',
  label: 'uzex.uz monitoringi',
  data_class: 'observed_public',
  price_types: [
    { price_type: 'range_min', label_uz: 'Minimal narx', primary: true },
    { price_type: 'range_max', label_uz: 'Maksimal narx', primary: false },
  ],
  products: [{ product_key: PRODUCT, label: 'Suyultirilgan gaz', registry_ids: ['exchange_listed'] }],
  entities: [{ entity_id: ENTITY, entity_label: ENTITY }],
  coverage_start: '2026-11-02',
  coverage_end: '2026-11-30',
  series_count: 2,
  source_url: 'https://www.uzex.uz',
}

const cell = (date: string, price: string | null, change_pct: number | null, flags: MatrixCell['flags'] = []): MatrixCell => ({
  date,
  status: price === null ? 'non_trading' : 'observed',
  price,
  change_pct,
  change_abs: null,
  flags,
  observation_ids: price === null ? [] : [`obs-${date}`],
})

const MAX_POINTS = [
  cell('2026-11-13', '11515999.0000', null),
  cell('2026-11-14', null, null),
  cell('2026-11-15', null, null),
  cell('2026-11-16', '11525000.0000', 0.078161, ['increase', 'episode_start', 'below_min_move']),
  cell('2026-11-17', '15550999.0000', 34.932746, ['increase', 'episode', 'sudden_increase']),
]
const MIN_POINTS = [
  cell('2026-11-16', '11499999.0000', null, ['unchanged']),
  cell('2026-11-17', '11550000.0000', 0.434791, ['increase']),
]

function maxEpisode(sourcePages: SourcePage[]): Episode {
  return episode({
    episode_key: `${ENTITY}:2026-11-16`,
    dataset_id: 'uzex_monitoring',
    entity_id: ENTITY,
    entity_label: ENTITY,
    product_key: PRODUCT,
    price_type: 'range_max',
    before_date: '2026-11-13',
    start_date: '2026-11-16',
    end_date: '2026-11-17',
    before_price: '11515999.0000',
    end_price: '15550999.0000',
    cumulative_pct: 35.038208,
    increases: 2,
    observation_ids: ['obs-2026-11-16', 'obs-2026-11-17'],
    source_pages: sourcePages,
  })
}

function series(priceType: 'range_max' | 'range_min', sourcePages = [{ contract_id: '424896', url: PAGE }]): EnterpriseSeries {
  const max = priceType === 'range_max'
  return enterpriseSeries({
    context: {
      dataset_id: 'uzex_monitoring',
      dataset_label: 'uzex.uz monitoringi',
      provenance: 'observed_public',
      coverage_start: '2026-11-02',
      coverage_end: '2026-11-30',
    },
    series_key: `uzex_monitoring|${ENTITY}|${PRODUCT}|${priceType}`,
    entity_id: ENTITY,
    entity_label: ENTITY,
    product_key: PRODUCT,
    spec_label: 'Suyultirilgan gaz',
    price_type: priceType,
    price_unit_label: 'so‘m/t',
    points: max ? MAX_POINTS : MIN_POINTS,
    episodes: max ? [maxEpisode(sourcePages)] : [],
    signals: max ? [signal({ product_key: PRODUCT, start_date: '2026-11-17', end_date: '2026-11-17', entity_label: ENTITY })] : [],
  })
}

type Handler = (url: URL) => { status?: number; body: unknown } | undefined

function stubApi(handler: Handler = () => undefined) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      const { status = 200, body } = handler(url) ?? routes(url)
      return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}

const notFound = { status: 404, body: { title: 'Not found', status: 404, detail: 'yo‘q', code: 'not_found' } }

function routes(url: URL): { status?: number; body: unknown } {
  if (url.pathname.endsWith('/surveillance/datasets')) return { body: [DATASET] }
  if (url.pathname.endsWith('/surveillance/rules')) return { body: [] }
  if (url.pathname.includes('/surveillance/uzex/enterprises/')) {
    return { body: series(url.searchParams.get('price_type') === 'range_min' ? 'range_min' : 'range_max') }
  }
  // The open exchange data is not a seller-level dataset for Market DNA.
  if (url.pathname.endsWith('/observations/datasets')) {
    return { body: [{ dataset_id: 'uzex_monitoring', data_class: 'observed_public', entity_level: 'product' }] }
  }
  return notFound
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/uzex/:entityId" element={<SeriesPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('UZEX signal page, contract 424896 (16→17.11.2026)', () => {
  it('opens with who, which contract and both bounds’ moves, then the chart and the three parts, the source last', async () => {
    stubApi()
    renderAt(PATH)
    const band = await screen.findByRole('region', { name: 'Harakat xulosasi' }, { timeout: SLOW })
    const fact = (term: string) => within(band).getByText(term, { selector: 'dt' }).nextElementSibling?.textContent
    expect(fact('Korxona')).toBe(ENTITY)
    expect(fact('Shartnoma')).toBe('424896')
    expect(fact('Tovar')).toBe('Suyultirilgan gaz')
    expect(fact('Sanalar')).toBe('16.11.2026 → 17.11.2026')
    // Maximum first, each label beside its own percentage, the prices it compares under it.
    await waitFor(() => expect(within(band).queryByLabelText('Minimal narx yuklanmoqda')).toBeNull(), { timeout: SLOW })
    const figures = within(band).getAllByText(/^(Maksimal|Minimal) narx$/).map((label) => label.parentElement!)
    expect(figures.map((f) => f.firstElementChild?.textContent)).toEqual(['Maksimal narx', 'Minimal narx'])
    expect(figures[0].textContent).toMatch(/\+34,93%/)
    expect(figures[0].textContent).toMatch(/11\s?525\s?000 → 15\s?550\s?999 so‘m\/t/)
    expect(figures[1].textContent).toMatch(/\+0,43%/)
    expect(figures[1].textContent).toMatch(/11\s?499\s?999 → 11\s?550\s?000 so‘m\/t/)

    // The page's order: the band, both bounds on one chart, the observed move, the possible explanation, the
    // confirming document, and the source's own page last.
    const sections = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)
    expect(sections).toEqual([
      'Minimal va maksimal narx',
      'Kuzatilgan harakat',
      'Ehtimoliy izoh',
      'Tasdiqlovchi hujjat holati',
      'Asl satrlarni ochish',
    ])
    expect(band.compareDocumentPosition(screen.getByRole('heading', { level: 2, name: 'Minimal va maksimal narx' }))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    )

    // One time axis, two labelled lines.
    await waitFor(() => expect(((priceCharts.at(-1)?.series ?? []) as unknown[]).length).toBe(2), { timeout: SLOW })
    expect(((priceCharts.at(-1)?.series ?? []) as { label: string; role: string }[]).map((s) => [s.label, s.role])).toEqual([
      ['Maksimal narx', 'primary'],
      ['Minimal narx', 'comparison'],
    ])

    // The formula is the episode's total, apart from the band's one-day move.
    expect(screen.getByText(/Epizod jami R, 13\.11\.2026 → 17\.11\.2026: R = 100 ×/)).toBeTruthy()

    // «Belgilar» in Uzbek, never the codes.
    expect(screen.getByText('Narx oshdi, O‘sish epizodi boshlandi, Ahamiyatsiz o‘zgarish')).toBeTruthy()
    expect(screen.queryByText(/episode_start|sudden_increase|below_min_move|unchanged/)).toBeNull()

    // The source's own page exactly as the server returned it.
    const source = screen.getByRole('region', { name: 'Asl satrlarni ochish' })
    const link = within(source).getByRole('link', { name: /Shartnoma 424896/ })
    expect(link.getAttribute('href')).toBe(PAGE)
    expect(link.getAttribute('target')).toBe('_blank')

    // Market DNA is not offered for open exchange data; the reason is stated.
    const explanation = screen.getByRole('region', { name: 'Ehtimoliy izoh' })
    expect(await within(explanation).findByText(/ochiq birja ma’lumotida bu korxonaning o‘z narx qatori yo‘q/, {}, { timeout: SLOW })).toBeTruthy()
    expect(within(explanation).getByRole('link', { name: 'Narx izohi' })).toBeTruthy()
  })

  it('says so when no source page is stored, and links Market DNA where dna lists the enterprise', async () => {
    stubApi((url) => {
      if (url.pathname.includes('/surveillance/uzex/enterprises/') && url.searchParams.get('price_type') === 'range_max') {
        return { body: series('range_max', []) }
      }
      if (url.pathname.endsWith('/observations/datasets')) {
        return { body: [{ dataset_id: 'uzex_monitoring', data_class: 'observed_public', entity_level: 'seller' }] }
      }
      if (url.pathname.endsWith('/market-dna/units')) {
        return {
          body: { tables: [{ name: 'units', columns: [{ name: 'entity_id' }], rows: [[ENTITY]] }] },
        }
      }
      return undefined
    })
    renderAt(PATH)
    const source = await screen.findByRole('region', { name: 'Asl satrlarni ochish' }, { timeout: SLOW })
    expect(within(source).getByText('Manba sahifasi saqlanmagan.')).toBeTruthy()
    expect(within(source).queryByRole('link')).toBeNull()
    const band = screen.getByRole('region', { name: 'Harakat xulosasi' })
    expect(within(band).getByText('Shartnoma', { selector: 'dt' }).nextElementSibling?.textContent).toBe('manbada ko‘rsatilmagan')
    const dna = await screen.findByRole('link', { name: 'Bozor DNKsi profili' }, { timeout: SLOW })
    expect(dna.getAttribute('href')).toBe(
      `/korxonalar/${encodeURIComponent(ENTITY)}?${new URLSearchParams({ dataset: 'uzex_monitoring', product: PRODUCT })}&price_type=range_max`,
    )
  })

  it('keeps the page when the other bound fails, and says which one', async () => {
    stubApi((url) =>
      url.pathname.includes('/surveillance/uzex/enterprises/') && url.searchParams.get('price_type') === 'range_min'
        ? { status: 503, body: { title: 'Xizmat band', status: 503, detail: 'Keyinroq urinib ko‘ring', code: 'unavailable' } }
        : undefined,
    )
    renderAt(PATH)
    const band = await screen.findByRole('region', { name: 'Harakat xulosasi' }, { timeout: SLOW })
    expect(await within(band).findByText(/Qator yuklanmadi/, {}, { timeout: SLOW })).toBeTruthy()
    expect(within(band).getByText(/\+34,93%/)).toBeTruthy()
    expect(screen.getByText(/Minimal narx qatori yuklanmadi/)).toBeTruthy()
    expect(screen.getByRole('heading', { level: 2, name: 'Narx qatori' })).toBeTruthy()
  })

  it('ignores a malformed date in the link and reads the selected episode’s last day', async () => {
    stubApi()
    renderAt(PATH.replace('date=2026-11-17', 'date=17.11.2026'))
    const band = await screen.findByRole('region', { name: 'Harakat xulosasi' }, { timeout: SLOW })
    expect(within(band).getByText('Sanalar', { selector: 'dt' }).nextElementSibling?.textContent).toBe('16.11.2026 → 17.11.2026')
  })
})
