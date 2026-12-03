// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import EntryPage from './EntryPage'
import { ProductSeries } from './ProductSeries'
import { DOCUMENTS, ENTRIES, RATES, REGISTRIES, REQUIREMENTS, dataset, entry, seriesResult } from './fixtures.test-helpers'
import GoodsPage from './GoodsPage'

// Permissions for the investigation entry on each series card: none by default (the entry hides itself).
const auth = vi.hoisted(() => ({ perms: new Set<string>() }))
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => auth.perms.has(p) }) }))

// jsdom has no canvas; the chart host renders its accessible name only.
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))
// The product page draws on PriceChart (tested on its own with the library mocked); here its inputs are recorded.
const priceCharts = vi.hoisted(() => [] as Record<string, unknown>[])
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: (props: { title: string } & Record<string, unknown>) => {
    priceCharts.push(props)
    return <div role="img" aria-label={props.title} data-price-chart="" />
  },
}))

beforeAll(() => installLayoutStubs())
afterEach(() => {
  priceCharts.length = 0
  vi.unstubAllGlobals()
  auth.perms.clear()
})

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

const routes: Handler = (url) => {
  const p = url.pathname
  if (p.endsWith('/regulatory/registries')) return { body: REGISTRIES }
  if (p.endsWith('/regulatory/products')) {
    const id = url.searchParams.get('registry_id')
    const essential = [entry({ id: 'eg-1', registry_id: 'essential_goods', position: '1', name_uz: 'Un', official_name: 'Ун', document_slug: 'vmq-716', applicability: 'retail', classification_code: null, units: [], coverage: [] })]
    return { body: id === 'essential_goods' ? essential : id ? ENTRIES : [...ENTRIES, ...essential] }
  }
  if (p.endsWith('/regulatory/documents')) return { body: DOCUMENTS }
  if (p.endsWith('/regulatory/requirements')) return { body: REQUIREMENTS }
  if (p.endsWith('/regulatory/reference-rates')) return { body: RATES }
  if (p.endsWith('/observations/datasets')) {
    return {
      body: [
        dataset(),
        dataset({ dataset_id: 'siat_retail', label: 'SIAT chakana narxlari', market_type: 'retail', entity_level: 'product', freq: 'month', price_types: [{ price_type: 'avg', label_uz: 'O‘rtacha', primary: true }], price_unit_label: null }),
        dataset({ dataset_id: 'uzex_registry_sample', label: 'Tashkilotchi namunasi', data_class: 'synthetic_evaluation' }),
      ],
    }
  }
  if (p.endsWith('/observations/series')) {
    return {
      body: seriesResult({
        quality: { limitations: ['Minimal va maksimal narxlar e’lon qilingan chegaralar: savdo yoki taklif chegarasi emas.'] },
      }),
    }
  }
  return { status: 404, body: { title: 'Not found', status: 404, detail: p, code: 'not_found' } }
}

function Where() {
  const location = useLocation()
  return <p data-testid="where">{location.pathname + location.search}</p>
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/tovarlar" element={<GoodsPage />} />
          <Route path="/tovarlar/:productId" element={<EntryPage />} />
        </Routes>
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const plain = (s: string | null) => (s ?? '').replace(/ | /g, ' ')

describe('GoodsPage', () => {
  it('lists the first registry with its legal source, positions in act order and observed coverage only', async () => {
    const calls = stubApi(routes)
    renderAt('/tovarlar')
    const table = await screen.findByRole('table', { name: /Birja savdolari orqali sotiladigan tovarlar: pozitsiyalar/ })
    expect(calls.find((u) => u.pathname.endsWith('/regulatory/products'))?.searchParams.get('registry_id')).toBe('exchange_listed')
    // Act order by position: 1, 2, 10 (numeric, not lexical).
    expect(within(table).getAllByRole('link').map((a) => a.textContent)).toEqual(['Цемент', 'Shakar', 'G‘alla'])
    expect(within(table).getByRole('link', { name: 'Shakar' }).getAttribute('href')).toBe('/tovarlar/el-2')
    // Coverage: the observed dataset only, never the synthetic sample outside its mode, as a short source tag whose
    // full name and class are its text for assistive technology and its title.
    expect(within(table).getByText('uzex.uz')).toBeTruthy()
    const full = within(table).getByText(/^uzex\.uz shakar \(/)
    expect(full.closest('li')?.getAttribute('title')).toBe(full.textContent)
    // This registry has codes, so its code column stays.
    expect(within(table).getByRole('columnheader', { name: 'Kod' })).toBeTruthy()
    expect(within(table).queryByText('Tashkilotchi namunasi')).toBeNull()
    // Legal source from /regulatory/documents, with its lex.uz link.
    expect(screen.getByRole('heading', { name: DOCUMENTS[0].title })).toBeTruthy()
    expect(screen.getByRole('link', { name: /Hujjat matni \(lex\.uz\)/ }).getAttribute('href')).toBe('https://lex.uz/uz/docs/3409608')
    expect(plain(screen.getByText(/pozitsiya ·/).textContent)).toBe('3 / 3 pozitsiya · kuzatuv bilan qamrab olingan: 1 · tahrir 28.12.2024')
    // Decision 54: uzex.uz data on the page carries the site's link.
    expect(screen.getByRole('link', { name: 'www.uzex.uz' }).getAttribute('href')).toBe('https://www.uzex.uz')
  })

  it('shows the 30-day requirement with the base rate in force on the read date', async () => {
    stubApi(routes)
    renderAt('/tovarlar?registry=essential_goods&as_of=2025-01-10')
    expect(await screen.findByRole('heading', { name: 'sharp_price_swing_30d' })).toBeTruthy()
    expect(plain((await screen.findByText(/% yillik/)).textContent)).toBe('14,00% yillik')
    // The criterion's own words and the threshold stay in view; the full wording and parameters open on request.
    expect(screen.getByText('narxlarning keskin o‘zgarishi').closest('[hidden]')).toBeNull()
    const more = screen.getByRole('button', { name: 'Nizom matni va parametrlar' })
    expect(more.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(more)
    await waitFor(() => expect(more.getAttribute('aria-expanded')).toBe('true'))
    expect(screen.getByText('30 kungacha davrda narx o‘sishi asosiy stavkadan kam bo‘lmasa.')).toBeTruthy()
    // No position of this registry has a code or a unit: those columns are left out, not a row of dashes.
    const table = await screen.findByRole('table')
    expect(within(table).queryByRole('columnheader', { name: 'Kod' })).toBeNull()
    expect(within(table).queryByRole('columnheader', { name: 'O‘lchov birligi' })).toBeNull()
  })

  it('filters by search and coverage through the URL, with a way back from an empty result', async () => {
    stubApi(routes)
    renderAt('/tovarlar')
    await screen.findByRole('table')
    fireEvent.change(screen.getByLabelText('Qidirish'), { target: { value: "g'alla" } })
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe("/tovarlar?q=g%27alla"))
    expect(screen.getByRole('link', { name: 'G‘alla' })).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Shakar' })).toBeNull()
    fireEvent.change(screen.getByLabelText('Qidirish'), { target: { value: 'yo‘q narsa' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Filtrlarni tozalash' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/tovarlar'))
  })

  it('shows only the synthetic sample, with its label, in synthetic evaluation mode', async () => {
    stubApi(routes)
    renderAt('/tovarlar?eval=1')
    const table = await screen.findByRole('table')
    expect(screen.getAllByText('Sintetik baholash — tashkilotchi namunasi').length).toBeGreaterThan(0)
    expect(within(table).getByText('Tashkilotchi namunasi')).toBeTruthy()
    expect(within(table).queryByText('uzex.uz shakar')).toBeNull()
    expect(screen.queryByRole('link', { name: 'www.uzex.uz' })).toBeNull() // the sample is not uzex.uz's data
  })

  it('shows an empty state before the registries are stored and the problem when they fail', async () => {
    stubApi((url) => (url.pathname.endsWith('/registries') ? { body: [] } : routes(url)))
    const first = renderAt('/tovarlar')
    expect(await screen.findByText('Reyestrlar hali yuklanmagan')).toBeTruthy()
    first.unmount()
    stubApi((url) =>
      url.pathname.endsWith('/registries')
        ? { status: 503, body: { title: 'Xato', status: 503, detail: 'Baza ishlamayapti', code: 'db_unavailable' } }
        : routes(url),
    )
    renderAt('/tovarlar')
    expect(await screen.findByText('Reyestrlar yuklanmadi')).toBeTruthy()
    expect(screen.getByText(/Baza ishlamayapti/)).toBeTruthy()
  })
})

describe('EntryPage', () => {
  it('offers an investigation on each series card to those who may open one', async () => {
    auth.perms.add('cases.create')
    stubApi(routes)
    renderAt('/tovarlar/el-2')
    const wholesale = await screen.findByRole('region', { name: 'Ulgurji va birja' })
    const card = within(wholesale).getByRole('article')
    expect(await within(card).findByRole('button', { name: /Tekshiruv ochish/ })).toBeTruthy()
  })

  it('shows the entry, its coverage and wholesale and retail series side by side, one chart per series', async () => {
    const calls = stubApi(routes)
    renderAt('/tovarlar/el-2')
    expect(await screen.findByRole('heading', { level: 1, name: 'Shakar' })).toBeTruthy()
    expect(screen.getByText('Birja savdolari orqali sotiladigan tovarlar · 2-pozitsiya')).toBeTruthy()
    const wholesale = await screen.findByRole('region', { name: 'Ulgurji va birja' })
    const retail = screen.getByRole('region', { name: 'Chakana' })
    expect(within(wholesale).getByRole('heading', { name: 'uzex.uz shakar savdolari' })).toBeTruthy()
    expect(within(retail).getByRole('heading', { name: 'SIAT chakana narxlari' })).toBeTruthy()
    // The synthetic sample is not drawn outside its mode.
    expect(screen.queryByRole('heading', { name: 'Tashkilotchi namunasi' })).toBeNull()
    await waitFor(() => expect(screen.getAllByRole('img', { name: /Shakar · minimal narx/ })).toHaveLength(2))
    // On the product page each series is a PriceChart: its observed prices as numbers, its unit, source and frequency.
    expect(document.querySelectorAll('[data-price-chart]')).toHaveLength(2)
    expect(priceCharts.at(-1)).toMatchObject({
      series: [
        {
          id: 'value',
          label: 'Mediana narx',
          role: 'primary',
          points: [
            { time: '2024-01-02', value: 9000000 },
            { time: '2024-01-03', value: 9050000 },
          ],
        },
      ],
      unit: 'so‘m/t',
      disclosure: { source: 'uzex.uz shakar savdolari' },
    })
    // The unit is the drawn series' own (its price column), even when the dataset has no single unit label.
    expect(within(retail).getByText(/so‘m\/t ·/)).toBeTruthy()
    expect(within(retail).queryByText(/birlik ko‘rsatilmagan/)).toBeNull()
    // The result's caveats are shown under every chart.
    expect(within(wholesale).getByRole('list', { name: 'Cheklovlar' }).textContent).toContain('savdo yoki taklif chegarasi emas')
    const series = calls.filter((u) => u.pathname.endsWith('/observations/series'))
    expect(series.map((u) => `${u.searchParams.get('dataset_id')}:${u.searchParams.get('price_type')}`).sort()).toEqual([
      'siat_retail:avg',
      'uzex_sugar:range_min',
    ])
  })

  it('says the unit is not stated only when the series column has none', async () => {
    stubApi((url) => {
      if (!url.pathname.endsWith('/observations/series')) return routes(url)
      const result = seriesResult()
      const table = result.tables![0]
      result.tables![0] = { ...table, columns: table.columns.map((c) => (c.name === 'value' ? { ...c, unit: null } : c)) }
      return { body: result }
    })
    renderAt('/tovarlar/el-2')
    const retail = await screen.findByRole('region', { name: 'Chakana' })
    expect(await within(retail).findByText(/birlik ko‘rsatilmagan/)).toBeTruthy()
    // The chart is told there is no unit, so it says so itself; it never guesses one.
    expect(priceCharts.at(-1)?.unit).toBeNull()
  })

  it('says so when the position is not in force on the read date', async () => {
    stubApi(routes)
    renderAt('/tovarlar/el-99?as_of=2025-01-10')
    expect(await screen.findByRole('heading', { level: 1, name: 'Pozitsiya topilmadi' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Ro‘yxatga qaytish' }).getAttribute('href')).toBe('/tovarlar?as_of=2025-01-10')
  })
})

describe('ProductSeries', () => {
  function renderCard(compact: boolean) {
    stubApi(routes)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    return render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <ProductSeries dataset={dataset()} compact={compact} />
        </MemoryRouter>
      </QueryClientProvider>,
    )
  }

  it('shows the figures and method in full on the product page', async () => {
    renderCard(false)
    expect(await screen.findByText(/Usul: Kunlik mediana/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Usul va ko‘rsatkichlar' })).toBeNull()
  })

  it('folds the figures and method in the compact card and keeps the limitations visible', async () => {
    renderCard(true)
    // The command center's compact card keeps its small ECharts line.
    expect(await screen.findByRole('img', { name: /Shakar · minimal narx/ })).toBeTruthy()
    expect(document.querySelector('[data-price-chart]')).toBeNull()
    const toggle = await screen.findByRole('button', { name: 'Usul va ko‘rsatkichlar' })
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    // The caveat a reader needs to read the figure stays in view.
    const limitation = screen.getByText(/e’lon qilingan chegaralar/)
    expect(limitation.closest('[hidden]')).toBeNull()
    fireEvent.click(toggle)
    await waitFor(() => expect(toggle.getAttribute('aria-expanded')).toBe('true'))
    expect(screen.getByText(/Usul: Kunlik mediana/)).toBeTruthy()
  })
})
