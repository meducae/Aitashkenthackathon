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

// The market watch (intl) and the map (atlas) are tested in their areas; here they must mount in their slots.
vi.mock('../intl/TerminalMarketWatch', () => ({ default: () => <p>Bozor kuzatuvi paneli</p> }))
vi.mock('../local/spatial/TerminalMapPanel', () => ({ default: () => <p>Hududlar xaritasi paneli</p> }))

beforeAll(() => installLayoutStubs())
afterEach(() => {
  charts.length = 0
  vi.unstubAllGlobals()
})

const row = (product_key: string, product_label: string, pct: number, value: string) => ({
  row_id: `uzex_sugar:${product_key}`,
  group: 'observed',
  product_id: product_key,
  dataset_id: 'uzex_sugar',
  dataset_label: 'uzex.uz shakar savdolari',
  region: null,
  district: null,
  product_key,
  product_label,
  spec_label: product_key === 'sugar' ? 'shartnoma 463665' : null,
  source_label: null,
  price_type: 'range_min',
  price_type_label: 'Minimal narx',
  // The read model's pair: the physical unit alone, and the unit the price is in (data's published-unit fix).
  unit: 't',
  price_unit_label: 'so‘m/t',
  freq: 'day',
  latest: { period: '2024-01-03', value },
  changes: [
    { interval: 'previous', basis: 'trading_day', from_period: '2024-01-02', to_period: '2024-01-03', comparable: true, pct_change: pct },
  ],
})
const WATCH = {
  groups: [
    {
      group: 'observed',
      label: 'Kuzatilgan narxlar',
      demo: false,
      rows: [row('sugar', 'Shakar', 2.5, '9050000'), row('flour', 'Un', -1.2, '4100000'), row('salt', 'Tuz', 0.4, '900000')],
    },
  ],
}

const DATASETS = [
  dataset({
    product_keys: [
      { product_key: 'sugar', label: 'Shakar', spec_label: 'TS-2' },
      { product_key: 'flour', label: 'Un', spec_label: null },
    ],
  }),
  dataset({ dataset_id: 'sample', label: 'Tashkilotchi namunasi', data_class: 'synthetic_evaluation' }),
]

function stubApi(watch: unknown = WATCH, datasets: unknown = DATASETS) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      const body = url.pathname.endsWith('/observations/datasets')
        ? datasets
        : url.pathname.endsWith('/observations/market-watch')
          ? watch
          : url.pathname.endsWith('/observations/series')
          ? seriesResult({ title_uz: `${url.searchParams.get('product_key')} · ${url.searchParams.get('price_type')}` })
          : {}
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

const watchOf = (...rows: ReturnType<typeof row>[]) => ({ groups: [{ ...WATCH.groups[0], rows }] })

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
    // intl's full table sits folded under the compact watch; atlas's map only for a dataset with regional values.
    await userEvent.setup().click(screen.getByRole('button', { name: 'Batafsil jadval va filtrlar' }))
    expect(await screen.findByText('Bozor kuzatuvi paneli')).toBeTruthy()
    expect(screen.queryByText('Hududlar xaritasi paneli')).toBeNull()
    await waitFor(() => expect(screen.getByTestId('dna').textContent).toBe('uzex_sugar|sugar|range_min|null'))
    await waitFor(() => expect(nav.search).toBe('?product_key=sugar&dataset_id=uzex_sugar&price_type=range_min'))
    // The synthetic sample is not offered under the observed origin.
    expect(charts.at(-1)).toMatchObject({ unit: 'so‘m/t', disclosure: { source: 'uzex.uz shakar savdolari', frequency: 'kunlik' } })
    // The inspector has one name, the navigation's («Market DNA»).
    expect(screen.getAllByText('Market DNA').length).toBeGreaterThan(0)
    expect(screen.queryByText('Bozor DNKsi')).toBeNull()
  })

  it('opens on sugar in the observed dataset with regional prices, the worked example, found by product id', async () => {
    const regional = dataset({
      dataset_id: 'narxstat',
      label: 'narx.stat.uz haftalik',
      data_class: 'aggregated_observations',
      market_type: 'retail',
      geography: 'region',
      freq: 'week',
      product_keys: [
        { product_key: 'onions~579be96c', label: 'Piyoz', spec_label: null },
        { product_key: 'sugar~25740219', label: 'Shakar', spec_label: null },
      ],
      price_types: [{ price_type: 'average_market', label_uz: 'O‘rtacha bozor narxi', primary: true, geography: 'region' }],
    })
    stubApi(WATCH, [...DATASETS, regional])
    renderAt('/grafik')
    expect(await screen.findByRole('img', { name: 'sugar~25740219 · average_market' })).toBeTruthy()
    await waitFor(() => expect(nav.search).toBe('?product_key=sugar%7E25740219&dataset_id=narxstat&price_type=average_market'))
  })

  it('without sugar, opens on the dataset’s largest move (either sign), never first drawing a flat series', async () => {
    stubApi(watchOf(row('sugar', 'Shakar', 0.001, '9050000'), row('flour', 'Un', -4, '4100000')))
    renderAt('/grafik')
    expect(await screen.findByRole('img', { name: 'flour · range_min' })).toBeTruthy()
    await waitFor(() => expect(nav.search).toBe('?product_key=flour&dataset_id=uzex_sugar&price_type=range_min'))
    expect(charts.some((c) => c.title === 'sugar · range_min')).toBe(false)
  })

  it('moves on once to another price type when the product has no series for the first, never looping (narx06, fuels)', async () => {
    const seriesCalls: URL[] = []
    const stubSeries = (missing: (priceType: string | null) => boolean) =>
      vi.stubGlobal(
        'fetch',
        vi.fn(async (input: string) => {
          const url = new URL(input, 'http://localhost')
          if (url.pathname.endsWith('/observations/series')) {
            seriesCalls.push(url)
            if (missing(url.searchParams.get('price_type'))) {
              return new Response(JSON.stringify({ title: 'Qator yo‘q', status: 422, detail: 'Bu narx turi uchun qator yo‘q', code: 'unprocessable' }), {
                status: 422,
                headers: { 'Content-Type': 'application/problem+json' },
              })
            }
            return new Response(JSON.stringify(seriesResult({ title_uz: `${url.searchParams.get('product_key')} · ${url.searchParams.get('price_type')}` })), {
              status: 200,
              headers: { 'Content-Type': 'application/json' },
            })
          }
          const body = url.pathname.endsWith('/observations/datasets') ? DATASETS : url.pathname.endsWith('/observations/market-watch') ? WATCH : {}
          return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
        }),
      )
    // Only the maximum is quoted for flour: the minimum (the primary type) answers 422, the page moves on to it.
    stubSeries((t) => t === 'range_min')
    renderAt('/grafik?product_key=flour&dataset_id=uzex_sugar')
    expect(await screen.findByRole('img', { name: 'flour · range_max' })).toBeTruthy()
    await waitFor(() => expect(nav.search).toContain('price_type=range_max'))
  })

  it('ends on the stated error when no price type has a series, after trying each once', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        const url = new URL(input, 'http://localhost')
        if (url.pathname.endsWith('/observations/series')) {
          return new Response(JSON.stringify({ title: 'Qator yo‘q', status: 422, detail: 'Bu narx turi uchun qator yo‘q', code: 'unprocessable' }), {
            status: 422,
            headers: { 'Content-Type': 'application/problem+json' },
          })
        }
        const body = url.pathname.endsWith('/observations/datasets') ? DATASETS : url.pathname.endsWith('/observations/market-watch') ? WATCH : {}
        return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
      }),
    )
    renderAt('/grafik?product_key=flour&dataset_id=uzex_sugar')
    expect(await screen.findByRole('heading', { name: 'Narx qatori yuklanmadi' })).toBeTruthy()
    const calls = (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map(([u]) => new URL(u, 'http://localhost'))
    const types = calls.filter((u) => u.pathname.endsWith('/observations/series')).map((u) => u.searchParams.get('price_type'))
    expect(new Set(types)).toEqual(new Set(['range_min', 'range_max']))
    expect(types.length).toBeLessThanOrEqual(3)
  })

  it('keeps the change chip in a narrow watch: the price may shrink and its unit sits under it (narx06)', async () => {
    const { readFileSync } = await import('node:fs')
    const css = readFileSync('src/features/terminal/ChartsTerminal.module.css', 'utf8')
    expect(css).toMatch(/\.watchQuote \{[^}]*grid-template-columns: minmax\(0, 1fr\) minmax\(0, max-content\) auto;/)
    expect(css).toMatch(/\.watchPrice \{[^}]*min-width: 0;/)
    expect(css).toMatch(/\.watchUnit \{[^}]*display: block;/)
  })

  it('opens on the first product when nothing in the dataset moved', async () => {
    stubApi(watchOf(row('sugar', 'Shakar', 0, '9050000'), row('flour', 'Un', 0.002, '4100000')))
    renderAt('/grafik')
    expect(await screen.findByRole('img', { name: 'sugar · range_min' })).toBeTruthy()
    await waitFor(() => expect(nav.search).toBe('?product_key=sugar&dataset_id=uzex_sugar&price_type=range_min'))
  })

  it('syncs a product picked in the watch list and the chart’s interval to every panel, and Back restores them', async () => {
    const user = userEvent.setup()
    stubApi()
    renderAt('/grafik?dataset_id=uzex_sugar&product_key=sugar&price_type=range_min')
    await screen.findByRole('img', { name: 'sugar · range_min' })
    await user.click(screen.getByRole('button', { name: /To‘plamdagi tovarlar/ }))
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

  it('draws a reported minimum and maximum as a band by default, never as candles', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        const url = new URL(input, 'http://localhost')
        const base = seriesResult()
        const body = url.pathname.endsWith('/observations/datasets')
          ? DATASETS
          : url.pathname.endsWith('/observations/market-watch')
            ? WATCH
            : {
              ...base,
              tables: [
                {
                  ...base.tables![0],
                  columns: [
                    { name: 'period', type: 'date', role: 'dimension', label_uz: 'Davr' },
                    { name: 'value_min', type: 'decimal', role: 'measure', label_uz: 'Minimal narx', unit: null },
                    { name: 'value_max', type: 'decimal', role: 'measure', label_uz: 'Maksimal narx', unit: null },
                  ],
                  rows: [
                    ['2026-11-27', '378202', '378300'],
                    ['2026-11-28', null, null],
                    ['2026-11-30', '378182', '378182'],
                  ],
                },
              ],
            }
        return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
      }),
    )
    renderAt('/grafik')
    await screen.findByRole('img')
    expect(charts.at(-1)).toMatchObject({
      kind: 'range',
      unit: null,
      range: [
        { time: '2026-11-27', min: 378202, max: 378300 },
        { time: '2026-11-30', min: 378182, max: 378182 },
      ],
    })
  })

  it('shows the dataset’s largest rises and falls in their colours, and the chart’s latest price and change; a mover selects its product', async () => {
    const user = userEvent.setup()
    stubApi()
    renderAt('/grafik?product_key=sugar&dataset_id=uzex_sugar&price_type=range_min')
    const strip = await screen.findByRole('list', { name: 'Eng katta o‘zgarishlar' })
    const items = within(strip).getAllByRole('button')
    // Rises from the largest, then falls from the largest; each is the server's comparable change with its interval.
    expect(items.map((b) => [b.textContent?.split(/[+−-]/)[0], b.getAttribute('data-direction')])).toEqual([
      ['Shakar', 'up'],
      ['Tuz', 'up'],
      ['Un', 'down'],
    ])
    expect(items[0].getAttribute('aria-pressed')).toBe('true')
    expect(items[0].textContent).toContain('02.01–03.01')
    // The quote above the chart: the row's latest price, unit and change, coloured by direction.
    // The quote is the paragraph above the chart (the watch rows print their units too).
    const quote = (await screen.findAllByText('so‘m/t', { selector: 'span' })).map((u) => u.closest('p')).find(Boolean)!
    // The quote prints the price unit (so‘m/t), never the bare physical unit (t): the supervisor's «12 223 kg».
    expect(quote.querySelector('span:nth-child(2)')?.textContent).toBe('so‘m/t')
    expect(quote.querySelector('[data-direction="up"]')).not.toBeNull()
    await user.click(items[2])
    await waitFor(() => expect(screen.getByTestId('dna').textContent).toBe('uzex_sugar|flour|range_min|null'))
    // The compact watch: name, price and coloured change per row; the chart's product is current.
    const watch = screen.getByRole('list', { name: 'Kuzatilgan narxlar: narxlar' })
    const rows = within(watch).getAllByRole('button')
    expect(rows).toHaveLength(3)
    // Each row states the unit the API gives, and what tells rows of one product apart (narx06 W1, W3).
    expect(rows.find((r) => r.textContent?.startsWith('Shakar'))?.textContent).toContain('so‘m/t')
    expect(rows.find((r) => r.textContent?.startsWith('Shakar'))?.textContent).toContain('shartnoma 463665')
    expect(rows.find((r) => r.getAttribute('aria-current') === 'true')?.textContent).toContain('Un')
    await user.click(rows.find((r) => r.textContent?.startsWith('Tuz'))!)
    await waitFor(() => expect(screen.getByTestId('dna').textContent).toBe('uzex_sugar|salt|range_min|null'))
  })

  it('never silently replaces a dataset or product another panel selected', async () => {
    stubApi()
    renderAt('/grafik?product_key=salt&dataset_id=uzex_sugar')
    expect(await screen.findByText('Tanlangan narx qatori bu grafikda yo‘q')).toBeTruthy()
    // The other panel's selection stays in the address.
    expect(nav.search).toBe('?product_key=salt&dataset_id=uzex_sugar')
    await waitFor(() => expect(screen.getByTestId('dna').textContent).toBe('uzex_sugar|salt|null|null'))
    expect(screen.queryByRole('img')).toBeNull()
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
