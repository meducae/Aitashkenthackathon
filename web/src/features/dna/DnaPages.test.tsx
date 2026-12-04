// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { configure } from '@testing-library/react'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import EnterprisesPage from './EnterprisesPage'
import EntityPage from './EntityPage'
import { DATASETS, dataset, decision, history, lineage, unitsResult } from './fixtures.test-helpers'

// ECharts cannot draw in jsdom: the chart is a labelled image here; its values table stays real.
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: ({ title }: { title: string }) => <div role="img" aria-label={title} />,
}))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))

configure({ asyncUtilTimeout: 5000 }) // a redirect and up to four requests in a row under a loaded machine
beforeAll(() => installLayoutStubs())
afterEach(() => {
  vi.unstubAllGlobals()
  permissions.clear()
})

type Handler = (url: URL) => { status?: number; body: unknown }

/** The unit page has loaded its history: the heading names the unit (it does from the units list while the history
 * loads) and the loading state is gone. */
async function loaded(name: string) {
  expect(await screen.findByRole('heading', { level: 1, name })).toBeTruthy()
  await waitFor(() => expect(screen.queryByRole('status', { name: 'Narx qarorlari tarixi yuklanmoqda' })).toBeNull())
}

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
  if (p.endsWith('/observations/datasets')) return { body: DATASETS }
  if (p.endsWith('/market-dna/units')) return { body: unitsResult() }
  if (p.endsWith('/market-dna/decision-history')) return { body: history() }
  if (p.endsWith('/sources/lineage')) return { body: lineage(url.searchParams.get('observation_id')!) }
  if (p.endsWith('/market-dna/E1') || p.endsWith('/market-dna/E5')) return { body: [] }
  return { status: 404, body: { title: 'Not found', status: 404, detail: p, code: 'not_found' } }
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/korxonalar" element={<EnterprisesPage />} />
          <Route path="/korxonalar/:entityId" element={<EntityPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('EnterprisesPage', () => {
  it('opens the first unit of the observed seller dataset, with the units in the rail', async () => {
    const calls = stubApi(routes)
    renderAt('/korxonalar')
    await loaded('Do‘kon 1')
    const rail = screen.getByRole('navigation', { name: 'Birliklar ro‘yxati' })
    const link = within(rail).getByRole('link', { name: 'Do‘kon 1' })
    expect(link.getAttribute('href')).toBe('/korxonalar/E1?dataset=retail_shelf&product=sugar')
    expect(link.getAttribute('aria-current')).toBe('page')
    expect(within(rail).getByText(/OWN-A/)).toBeTruthy() // an observed source names its verified owner
    expect(within(rail).getByText('e’lon qilingan narx emas')).toBeTruthy() // E2 has no posted price type
    expect(screen.getByText(/1 ta o‘rtacha qator kirmadi/)).toBeTruthy()
    const unitCall = calls.find((u) => u.pathname.endsWith('/market-dna/units'))!
    expect(unitCall.searchParams.get('dataset_id')).toBe('retail_shelf')
    expect(screen.queryByText('Tashkilotchi namunasi')).toBeNull() // the synthetic sample stays out of this mode
    expect(within(rail).queryByText('eskirgan')).toBeNull()
  })

  it('marks each stale unit in the rail with the server’s flag', async () => {
    const stale = unitsResult()
    stale.tables![0].columns.push({ name: 'stale', type: 'boolean', role: 'annotation', label_uz: 'Eskirgan' })
    stale.tables![0].rows = stale.tables![0].rows.map((r, i) => [...r, i === 0])
    stubApi((url) => (url.pathname.endsWith('/market-dna/units') ? { body: stale } : routes(url)))
    renderAt('/korxonalar')
    const rail = await screen.findByRole('navigation', { name: 'Birliklar ro‘yxati' })
    expect(within(rail).getAllByText('eskirgan')).toHaveLength(1) // unit E1 only
  })

  it('leaves the previous mode’s units at once when the mode changes', async () => {
    let release: (() => void) | undefined
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        const url = new URL(input, 'http://localhost')
        if (url.pathname.endsWith('/market-dna/units') && url.searchParams.get('dataset_id') === 'retail_shelf') {
          await new Promise<void>((resolve) => (release = resolve))
        }
        const synthetic = url.searchParams.get('dataset_id') === 'uzex_registry_sample'
        const body = url.pathname.endsWith('/market-dna/units')
          ? unitsResult({
              tables: [{ ...unitsResult().tables![0], rows: [[synthetic ? 'S1' : 'E1', synthetic ? 'S-1a2b' : 'Do‘kon 1', 'store', null, null, null, 'executed', true, 1, 5, '2025-01-02', '2025-06-24']] }],
            })
          : /\/market-dna\/(S1|E1)$/.test(url.pathname)
            ? [] // no stored profiles
            : url.pathname.endsWith('/decision-history')
            ? history(synthetic ? { entity_id: 'S1', entity_label: 'S-1a2b', context: { dataset_id: 'uzex_registry_sample', dataset_label: 'Tashkilotchi namunasi', provenance: 'synthetic_evaluation', demo: false } } : {})
            : routes(url).body
        return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
      }),
    )
    renderAt('/korxonalar?eval=1')
    await loaded('S-1a2b')
    fireEvent.click(screen.getByRole('switch'))
    await waitFor(() => expect(screen.queryByRole('link', { name: 'S-1a2b' })).toBeNull())
    release?.()
    await loaded('Do‘kon 1')
  })

  it('runs on the labelled synthetic sample when the snapshot has no observed seller data (decision 53)', async () => {
    // A product-level observed dataset and seller-level estimates: neither is observed seller data.
    const estimates = dataset({ dataset_id: 'dna_estimates', label: 'Baholangan parametrlar', data_class: 'estimated_parameters' })
    stubApi((url) => (url.pathname.endsWith('/observations/datasets') ? { body: [DATASETS[1], DATASETS[2], estimates] } : routes(url)))
    renderAt('/korxonalar')
    const rail = await screen.findByRole('navigation', { name: 'Birliklar ro‘yxati' })
    expect(within(rail).getByRole('link', { name: 'Do‘kon 1' }).getAttribute('href')).toBe(
      '/korxonalar/E1?dataset=uzex_registry_sample&product=sugar&eval=1',
    )
    const toggle = screen.getByRole('switch') as HTMLInputElement
    expect(toggle.checked).toBe(true) // the sample is shown, and its mode is fixed
    expect(toggle.hasAttribute('disabled') || toggle.getAttribute('aria-disabled') === 'true').toBe(true)
  })

  it('says a product-level dataset gives no Market DNA profile, and switches to nothing else', async () => {
    const calls = stubApi(routes)
    renderAt('/korxonalar?dataset=siat_retail&product=sugar')
    expect(await screen.findByText('Bu tovar uchun Market DNA profili yo‘q')).toBeTruthy()
    expect(screen.getByText(/«SIAT chakana narxlari» mahsulot darajasida/)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Sotuvchi narxlari bo‘yicha birliklar' }).getAttribute('href')).toBe('/korxonalar')
    expect(calls.some((u) => u.pathname.includes('/market-dna/'))).toBe(false) // no other dataset's units, no redirect
  })

  it('says a product the dataset does not list has no profile, and an unknown dataset is not found', async () => {
    stubApi(routes)
    const first = renderAt('/korxonalar?dataset=retail_shelf&product=nope')
    expect(await screen.findByText('Bu tovar uchun Market DNA profili yo‘q')).toBeTruthy()
    expect(screen.getByText('«Do‘kon javon narxlari» to‘plamida bu tovarning narx qatori yo‘q.')).toBeTruthy()
    first.unmount()
    renderAt('/korxonalar?dataset=nope')
    expect(await screen.findByText('Maʼlumotlar to‘plami topilmadi')).toBeTruthy()
  })

  it('offers only the synthetic sample in evaluation mode, and keeps the mode in the links', async () => {
    const calls = stubApi(routes)
    renderAt('/korxonalar?eval=1')
    const link = await screen.findByRole('link', { name: 'Do‘kon 1' })
    expect(link.getAttribute('href')).toBe('/korxonalar/E1?dataset=uzex_registry_sample&product=sugar&eval=1')
    expect(calls.find((u) => u.pathname.endsWith('/market-dna/units'))!.searchParams.get('dataset_id')).toBe(
      'uzex_registry_sample',
    )
  })
})

describe('EntityPage', () => {
  const path = '/korxonalar/E1?dataset=retail_shelf&product=sugar'

  it('marks only the largest moves on a long history and says the table keeps every decision', async () => {
    const day = (i: number) => `2025-${String(1 + Math.floor(i / 28)).padStart(2, '0')}-${String(1 + (i % 28)).padStart(2, '0')}`
    const decisions = Array.from({ length: 41 }, (_, i) => decision({ obs_date: day(i), change_pct: i + 1 }))
    stubApi((url) => (url.pathname.endsWith('/decision-history') ? { body: history({ decisions }) } : routes(url)))
    renderAt(path)
    expect(await screen.findByText(/41 ta qaror · eng katta 12 tasi belgilangan; hammasi jadvalda/)).toBeTruthy()
  })

  it('refuses a link into a generated demo dataset without requesting it', async () => {
    const demo = dataset({ dataset_id: 'demo_retail', label: 'Namuna chakana', data_class: 'synthetic_evaluation', demo: true })
    const calls = stubApi((url) => (url.pathname.endsWith('/observations/datasets') ? { body: [...DATASETS, demo] } : routes(url)))
    renderAt('/korxonalar/E1?dataset=demo_retail&product=sugar&eval=1')
    expect(await screen.findByText('Sintetik demo maʼlumotlar faqat simulyatsiya va baholashda ishlatiladi.')).toBeTruthy()
    expect(calls.some((u) => u.pathname.includes('/market-dna/') && u.searchParams.get('dataset_id') === 'demo_retail')).toBe(false)
  })

  it('says the enterprise is not found for a link without its dataset and product, with the way back', async () => {
    stubApi(routes)
    renderAt('/korxonalar/does-not-exist')
    expect(await screen.findByRole('heading', { level: 1, name: 'Korxona topilmadi' })).toBeTruthy()
    expect(screen.queryByText('Narx qatori tanlanmagan')).toBeNull()
    expect(screen.getByRole('link', { name: 'Birliklar ro‘yxati' }).getAttribute('href')).toBe('/korxonalar')
  })

  it('says the enterprise is not found when the dataset does not have it, not a load error', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/decision-history')
        ? { status: 422, body: { title: 'x', status: 422, detail: '«E9» birligi «retail_shelf» to‘plamida yo‘q.', code: 'unknown_entity' } }
        : routes(url),
    )
    renderAt('/korxonalar/E9?dataset=retail_shelf&product=sugar')
    expect(await screen.findByText('Korxona topilmadi')).toBeTruthy()
    expect(screen.queryByText('Narx qarorlari tarixi yuklanmadi')).toBeNull()
    expect(screen.getByRole('link', { name: 'Birliklar ro‘yxati' }).getAttribute('href')).toBe('/korxonalar?dataset=retail_shelf&product=sugar')
  })

  it('says the product is not in the current snapshot for an old link’s product key, not a load error', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/decision-history')
        ? { status: 422, body: { title: 'x', status: 422, detail: '«sugar~old» mahsuloti «retail_shelf» to‘plamida yo‘q.', code: 'unknown_product_key' } }
        : routes(url),
    )
    renderAt('/korxonalar/E1?dataset=retail_shelf&product=sugar~old')
    expect(await screen.findByText('Tovar joriy snapshotda yo‘q')).toBeTruthy()
    expect(screen.queryByText('Narx qarorlari tarixi yuklanmadi')).toBeNull()
    // The way back drops the stale key: the units list opens the dataset's current first product.
    expect(screen.getByRole('link', { name: 'Birliklar ro‘yxati' }).getAttribute('href')).toBe('/korxonalar?dataset=retail_shelf')
  })

  it('names the profile’s model, with the raw id only as its tooltip', async () => {
    const profile = {
      entity_id: 'E1', dataset_id: 'retail_shelf', product_key: 'sugar', price_type: 'retail_shelf',
      window_start: '2025-01-02', window_end: '2025-06-24',
      parameters: [
        {
          parameter_id: 'volatility', component: 'price_behavior', label_uz: 'O‘zgaruvchanlik', value: 1, unit: '%',
          method: 'm', source_dataset: 'retail_shelf', period_start: '2025-01-02', period_end: '2025-06-24', n_obs: 100,
          coverage: 1, uncertainty: null, validation: {}, model_version: 'market_dna/1.1.0', status: 'observed', note_uz: null,
        },
      ],
    }
    stubApi((url) => (url.pathname.endsWith('/market-dna/E1') ? { body: [profile] } : routes(url)))
    renderAt(path)
    const region = await screen.findByRole('region', { name: 'DNK profili' })
    expect((await within(region).findByText('Bozor DNKsi modeli 1.1.0')).getAttribute('title')).toBe('market_dna/1.1.0')
    expect(within(region).queryByText(/market_dna\/1\.1\.0/)).toBeNull()
  })

  it('names the unit as the list does, with the dataset’s class, before its history loads', async () => {
    stubApi((url) => (url.pathname.endsWith('/decision-history') ? { status: 500, body: { title: 'x', status: 500 } } : routes(url)))
    renderAt(path)
    expect(await screen.findByRole('heading', { level: 1, name: 'Do‘kon 1' })).toBeTruthy() // not the code E1
    expect(await screen.findByText('Narx qarorlari tarixi yuklanmadi')).toBeTruthy()
    expect(screen.queryByRole('heading', { level: 1, name: 'E1' })).toBeNull()
  })

  it('names its source under the series: the organizer sample by name, an observed dataset by its label', async () => {
    const sample = { dataset_id: 'uzex_registry_sample', dataset_label: 'Tashkilotchi namunasi', provenance: 'synthetic_evaluation' as const, demo: false }
    stubApi((url) => (url.pathname.endsWith('/decision-history') ? { body: history({ context: sample }) } : routes(url)))
    const first = renderAt('/korxonalar/E1?dataset=uzex_registry_sample&product=sugar&eval=1')
    expect((await screen.findAllByText(/manba tashkilotchi namunasi \(sintetik\)/)).length).toBeGreaterThan(0)
    expect(screen.queryByText(/ko‘rsatilmagan/)).toBeNull()
    first.unmount()
    vi.unstubAllGlobals()
    stubApi(routes)
    renderAt(path)
    expect((await screen.findAllByText(/manba Do‘kon javon narxlari/)).length).toBeGreaterThan(0)
  })

  it('shows the decision history with its as-of date, origin, series kind, events and the parallel-move question', async () => {
    stubApi(routes)
    renderAt(path)
    await loaded('Do‘kon 1')
    expect(screen.getAllByText(/holati: 24\.06\.2025/).length).toBeGreaterThan(0)
    expect(screen.getByText('Ruxsat bilan olingan manba: Do‘kon javon narxlari')).toBeTruthy()
    expect(screen.getByText('Do‘kon e’lon qilgan narx')).toBeTruthy()
    expect(screen.getByText('Narx qarorlari (2)')).toBeTruthy()
    expect(screen.getByText('Chegirma boshlandi: «aksiya».')).toBeTruthy()
    expect(screen.getByText(/mustaqil sabab bormi\?/)).toBeTruthy()
    expect(screen.getByText('shu egasi · sanalmagan')).toBeTruthy()
    expect(screen.getByText('Kuzatuvlar faqat ish kunlari.')).toBeTruthy()
    expect(screen.getByText('Bu qator uchun DNK profili hali hisoblanmagan.')).toBeTruthy()
  })

  it('opens the price explanation of a decision, prefilled with its own period and the unit', async () => {
    stubApi(routes)
    renderAt(path)
    const table = await screen.findByRole('table', { name: /Narx qarorlari/ })
    expect(within(table).getByRole('link', { name: 'Izohlash: 01.04.2025' }).getAttribute('href')).toBe(
      '/narx-izohi?dataset=retail_shelf&product=sugar&start=2025-04-01&end=2025-04-01&entity=E1&price_type=retail_shelf',
    )
  })

  it('draws the series with its gap and opens a point’s own rows in the inspector', async () => {
    const calls = stubApi(routes)
    renderAt(path)
    const series = await screen.findByRole('region', { name: 'Narx qatori' })
    expect(within(series).getByRole('img')).toBeTruthy()
    fireEvent.click(within(series).getByText(/Qiymatlar jadvali/))
    const table = await within(series).findByRole('region', { name: 'Kuzatuvlar jadvali' })
    // The break is dated at the first unobserved period the server names (missing_from), with no value and no row.
    const gap = within(table).getByRole('row', { name: /04\.02\.2025/ })
    expect(within(gap).queryByRole('button')).toBeNull()
    fireEvent.click(within(within(table).getByRole('row', { name: /31\.03\.2025/ })).getByRole('button', { name: 'Manba qatori' }))
    expect(await screen.findByRole('complementary', { name: '31.03.2025 · kuzatuv' })).toBeTruthy()
    const rail = screen.getByRole('navigation', { name: 'Birliklar ro‘yxati' })
    expect(within(rail).getAllByRole('link').some((a) => a.getAttribute('href')!.includes('at='))).toBe(false) // a unit change drops the choice
    await waitFor(() =>
      expect(calls.filter((u) => u.pathname.endsWith('/sources/lineage')).map((u) => u.searchParams.get('observation_id'))).toEqual([
        'E1:2025-03-31',
      ]),
    )
  })

  it('names the product by its Uzbek label on the unit page, never the source’s own text', async () => {
    const spec = 'Аммиачная селитра марки «Б», в мешках'
    const uzex = [
      {
        ...DATASETS[0],
        product_keys: [{ product_key: 'sugar', label: 'Ammiak selitrasi · marki «B», v meshkax', spec_label: spec, source_label: spec, label_basis: 'transliteration' }],
      },
      ...DATASETS.slice(1),
    ]
    stubApi((url) => (url.pathname.endsWith('/observations/datasets') ? { body: uzex } : routes(url)))
    renderAt(path)
    await loaded('Do‘kon 1')
    expect(screen.getAllByText(/Ammiak selitrasi · marki «B», v meshkax/).length).toBeGreaterThan(0)
    expect(screen.queryAllByText(/Аммиачная селитра/)).toEqual([])
  })

  it('names the source its terms require on the unit page (decision 54)', async () => {
    const uzex = [{ ...DATASETS[0], source_url: 'https://www.uzex.uz/Trade/OffersMonitoring' }, ...DATASETS.slice(1)]
    stubApi((url) => (url.pathname.endsWith('/observations/datasets') ? { body: uzex } : routes(url)))
    renderAt(path)
    expect((await screen.findByRole('link', { name: 'www.uzex.uz' })).getAttribute('href')).toBe('https://www.uzex.uz/Trade/OffersMonitoring')
  })

  it('draws the decision days as bars coloured by direction', async () => {
    stubApi(routes)
    renderAt(path)
    expect(await screen.findByRole('img', { name: 'Narx qarorlari: 2 ta (oshish 2, pasayish 0), o‘zgarish foizda' })).toBeTruthy()
  })

  it('traces a decision to its original rows through lineage', async () => {
    const calls = stubApi(routes)
    renderAt(path)
    const table = await screen.findByRole('table', { name: /Narx qarorlari/ })
    const dalil = within(table).getByRole('button', { name: 'Dalil: 01.04.2025' })
    dalil.focus()
    fireEvent.click(dalil)
    const panel = await screen.findByRole('region', { name: 'Manba dalillari' })
    // The button stays (focus is kept) and says it is open.
    expect(within(table).getByRole('button', { name: 'Dalil: 01.04.2025' }).getAttribute('aria-pressed')).toBe('true')
    expect(document.activeElement).toBe(within(table).getByRole('button', { name: 'Dalil: 01.04.2025' }))
    expect(await within(panel).findByText(/dokon\.csv/)).toBeTruthy()
    const traced = calls.filter((u) => u.pathname.endsWith('/sources/lineage')).map((u) => u.searchParams.get('observation_id'))
    expect(traced.sort()).toEqual(['E1:2025-03-31', 'E1:2025-04-01'])
  })

  it('offers a hypotheses case for this seller only with the permission, and links back to a case it came from', async () => {
    stubApi(routes)
    const first = renderAt(path)
    await loaded('Do‘kon 1')
    expect(screen.queryByRole('button', { name: /Tekshiruv ochish/ })).toBeNull() // no cases.create
    first.unmount()
    permissions.add('cases.create')
    const second = renderAt(path)
    expect(await screen.findByRole('button', { name: /Tekshiruv ochish/ })).toBeTruthy()
    second.unmount()
    permissions.add('cases.read')
    renderAt(`${path}&case=C-7`)
    const back = await screen.findByRole('link', { name: 'Gipotezalar' })
    expect(back.getAttribute('href')).toBe('/tekshiruvlar/C-7/gipotezalar')
  })

  it('shows the empty history of a store without rows', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/decision-history')
        ? { body: history({ entity_id: 'E5', entity_label: 'E5', observations: 0, decisions: [], events: [], parallel_moves: [], as_of: null, limitations: ['Bu do‘kon uchun kuzatuv yuklanmagan.'] }) }
        : routes(url),
    )
    renderAt('/korxonalar/E5?dataset=retail_shelf&product=sugar')
    expect(await screen.findByRole('heading', { name: 'Bu do‘kon uchun kuzatuv yuklanmagan' })).toBeTruthy()
    expect(screen.queryByText(/Narx qarorlari \(/)).toBeNull()
    // The sources page for every market type; the hidden retail page is never linked (PRODUCT.md, final round).
    expect(screen.getByRole('link', { name: 'Ma’lumot va metodologiya' }).getAttribute('href')).toBe('/manbalar')
    expect(screen.queryByRole('link', { name: /yuklash/i })).toBeNull()
  })

  it('opens the stores of one district from the district evidence flow (directive 06 frame 5)', async () => {
    stubApi(routes)
    renderAt('/korxonalar?dataset=retail_shelf&product=sugar&district=Yashnobod')
    await loaded('Do‘kon 1')
    const rail = await screen.findByRole('navigation', { name: 'Birliklar ro‘yxati' })
    const links = within(rail).getAllByRole('link')
    expect(links.map((a) => a.textContent)).toEqual(['Do‘kon 1']) // Do‘kon 2 states no district
    expect(links[0].getAttribute('href')).toBe('/korxonalar/E1?dataset=retail_shelf&product=sugar&district=Yashnobod')
    expect(screen.getByText('Tuman: Yashnobod')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Barcha tumanlar' }).getAttribute('href')).toBe('/korxonalar?dataset=retail_shelf&product=sugar')
  })

  it('says when a district has no store with its own prices', async () => {
    stubApi(routes)
    renderAt('/korxonalar?dataset=retail_shelf&product=sugar&district=Chilonzor')
    expect(await screen.findByRole('heading', { name: 'Chilonzor tumanida o‘z narx qatori bor birlik yo‘q' })).toBeTruthy()
  })

  it('opens the dataset’s primary price type when the unit has several, and offers the switch', async () => {
    const units = unitsResult()
    units.tables![0].rows = units.tables![0].rows.map((r) => (r[0] === 'E1' ? r.map((v, i) => (i === 6 ? 'retail_avg, retail_shelf' : v)) : r))
    const calls = stubApi((url) =>
      url.pathname.endsWith('/decision-history') && !url.searchParams.get('price_type')
        ? { status: 422, body: { title: 'x', status: 422, detail: 'Narx turini tanlang.', code: 'price_type_required', known: 'retail_avg, retail_shelf' } }
        : url.pathname.endsWith('/market-dna/units')
          ? { body: units }
          : routes(url),
    )
    renderAt(path)
    await loaded('Do‘kon 1')
    const histories = calls.filter((u) => u.pathname.endsWith('/decision-history')).map((u) => u.searchParams.get('price_type'))
    expect(histories).toEqual(['retail_shelf']) // the primary type from the units list: no probe, no 422, never both
    expect(screen.getByText(/Shakar · Javon narxi/)).toBeTruthy() // the type's label, not its code
    expect(screen.getAllByText('Narx turi').length).toBeGreaterThan(0) // the switch to the unit's other type
  })

  it('opens a unit whose types miss the primary on the dataset’s first type it has, with no 422 and no question', async () => {
    // uzex.uz: the dataset's primary is the min/max pair `range`, which no unit lists.
    const uzex = [{ ...DATASETS[0], price_types: [
      { price_type: 'range', label_uz: 'Narx oralig‘i', primary: true },
      { price_type: 'range_min', label_uz: 'Eng past narx', primary: false },
      { price_type: 'range_max', label_uz: 'Eng yuqori narx', primary: false },
    ] }, ...DATASETS.slice(1)]
    const units = unitsResult()
    units.tables![0].rows = units.tables![0].rows.map((r) => (r[0] === 'E1' ? r.map((v, i) => (i === 6 ? 'range_max, range_min' : v)) : r))
    const calls = stubApi((url) =>
      url.pathname.endsWith('/observations/datasets') ? { body: uzex } : url.pathname.endsWith('/market-dna/units') ? { body: units } : routes(url),
    )
    renderAt(path)
    await loaded('Do‘kon 1')
    const histories = calls.filter((u) => u.pathname.endsWith('/decision-history')).map((u) => u.searchParams.get('price_type'))
    expect(histories).toEqual(['range_min'])
    expect(screen.queryByText(/turlar aralashtirilmaydi/)).toBeNull()
    expect(screen.getAllByText('Narx turi').length).toBeGreaterThan(0) // the switch to the unit's other type
  })

  it('opens a unit the list does not name on a type from the server’s answer', async () => {
    const calls = stubApi((url) =>
      url.pathname.endsWith('/decision-history') && !url.searchParams.get('price_type')
        ? { status: 422, body: { title: 'x', status: 422, detail: 'Narx turini tanlang.', code: 'price_type_required', known: 'retail_avg, retail_shelf' } }
        : routes(url),
    )
    renderAt('/korxonalar/E9?dataset=retail_shelf&product=sugar')
    await loaded('Do‘kon 1')
    const histories = calls.filter((u) => u.pathname.endsWith('/decision-history')).map((u) => u.searchParams.get('price_type'))
    expect(histories).toEqual([null, 'retail_shelf'])
  })

  it('never requests a synthetic sample outside evaluation mode', async () => {
    const calls = stubApi(routes)
    renderAt('/korxonalar/E1?dataset=uzex_registry_sample&product=sugar')
    expect(await screen.findByText(/faqat sintetik baholash rejimida/)).toBeTruthy()
    expect(screen.getByRole('heading', { level: 1 })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Baholash rejimida ochish' }).getAttribute('href')).toContain('eval=1')
    expect(screen.queryByText(/Narx qarorlari/)).toBeNull()
    const fetched = calls.filter((u) => u.pathname.includes('/market-dna/')).map((u) => u.searchParams.get('dataset_id'))
    expect(fetched.every((d) => d === 'retail_shelf')).toBe(true) // the rail of the observed mode only
  })

  it('never requests simulation outputs here, in either mode', async () => {
    const calls = stubApi((url) =>
      url.pathname.endsWith('/observations/datasets')
        ? { body: [...DATASETS, dataset({ dataset_id: 'sim_run', label: 'Simulyatsiya', data_class: 'simulation_output' })] }
        : routes(url),
    )
    renderAt('/korxonalar/E1?dataset=sim_run&product=sugar&eval=1')
    expect(await screen.findByText('Bu bo‘limda ko‘rsatilmaydi')).toBeTruthy()
    expect(calls.some((u) => u.pathname.includes('/market-dna/') && u.searchParams.get('dataset_id') === 'sim_run')).toBe(false)
    expect(calls.some((u) => u.pathname.endsWith('/decision-history'))).toBe(false)
  })

  it('never fetches a dataset the list does not name', async () => {
    const calls = stubApi(routes)
    renderAt('/korxonalar/E1?dataset=other&product=sugar')
    expect(await screen.findByText('Maʼlumotlar to‘plami topilmadi')).toBeTruthy()
    expect(calls.some((u) => u.searchParams.get('dataset_id') === 'other')).toBe(false)
  })

  it('checks the class of the answer too', async () => {
    stubApi((url) =>
      url.pathname.endsWith('/decision-history')
        ? { body: history({ owner_id: null, context: { dataset_id: 'retail_shelf', dataset_label: 'Boshqa', provenance: 'synthetic_evaluation', demo: false } }) }
        : routes(url),
    )
    renderAt(path)
    expect(await screen.findByText(/faqat sintetik baholash rejimida/)).toBeTruthy()
    expect(screen.queryByText(/Narx qarorlari/)).toBeNull()
  })

  it('opens an observed unit in evaluation mode only through a link back to the observed mode', async () => {
    const calls = stubApi(routes)
    renderAt(`${path}&eval=1`)
    const back = await screen.findByRole('link', { name: 'Kuzatilgan narxlar bilan ochish' })
    expect(back.getAttribute('href')).not.toContain('eval')
    expect(calls.some((u) => u.pathname.endsWith('/decision-history'))).toBe(false)
    const rail = await screen.findByRole('navigation', { name: 'Birliklar ro‘yxati' })
    expect(within(rail).getAllByRole('link').every((a) => a.getAttribute('href')!.includes('dataset=uzex_registry_sample'))).toBe(true)
  })

  it('draws the stored parameters as estimates with intervals, one unit per chart, and lists the gaps', async () => {
    const parameter = (over: object) => ({
      parameter_id: 'wholesale_long_run', component: 'pass_through', label_uz: 'Ulgurji: uzoq muddatli ta’sir (Σβ)',
      value: 0.9, unit: 'elastiklik', method: 'dl', source_dataset: 'retail_shelf', period_start: '2025-01-02',
      period_end: '2025-05-30', n_obs: 100, coverage: 1, uncertainty: { ci_low: 0.7, ci_high: 1.1 }, validation: {},
      model_version: 'market_dna/1.1.0', status: 'estimated', note_uz: null, ...over,
    })
    const profile = {
      entity_id: 'E1', dataset_id: 'retail_shelf', product_key: 'sugar', price_type: 'retail_shelf',
      window_start: '2025-01-02', window_end: '2025-06-24',
      parameters: [
        parameter({}),
        parameter({ parameter_id: 'fx_long_run', label_uz: 'USD/UZS: uzoq muddatli ta’sir (Σβ)', value: null, uncertainty: null, status: 'not_identifiable', note_uz: 'kurs o‘zgarmagan' }),
        parameter({ parameter_id: 'volatility', component: 'price_behavior', label_uz: 'O‘zgaruvchanlik', value: 1.2, unit: '%' }),
      ],
    }
    stubApi((url) => (url.pathname.endsWith('/market-dna/E1') ? { body: [profile] } : routes(url)))
    renderAt(path)
    expect(await screen.findByRole('img', { name: /Ta’sirchanlik \(elastiklik\): 1 ta parametr/ })).toBeTruthy()
    expect(screen.getByRole('img', { name: /Narx xulqi \(%\): 1 ta parametr/ })).toBeTruthy()
    expect(screen.getByText(/USD\/UZS: uzoq muddatli ta’sir \(Σβ\): baholanmadi \(kurs o‘zgarmagan\)/)).toBeTruthy()
  })

  it('states each parameter’s required sample under its observation count', async () => {
    const profile = {
      entity_id: 'E1', dataset_id: 'retail_shelf', product_key: 'sugar', price_type: 'retail_shelf',
      window_start: '2025-01-02', window_end: '2025-06-24',
      parameters: [
        {
          parameter_id: 'price_change_frequency', component: 'price_behavior', label_uz: 'Narx o‘zgarishi chastotasi',
          value: 0.4, unit: 'ulush', method: 'o‘zgargan / yaroqli intervallar', source_dataset: 'retail_shelf',
          period_start: '2025-01-02', period_end: '2025-06-24', n_obs: 120, coverage: 1,
          uncertainty: { ci_low: 0.3, ci_high: 0.5 }, validation: {}, model_version: 'market_dna/1.1.0',
          status: 'observed', note_uz: null, min_n: 10, min_n_basis: 'yaroqli ketma-ket interval',
        },
      ],
    }
    stubApi((url) => (url.pathname.endsWith('/market-dna/E1') ? { body: [profile] } : routes(url)))
    renderAt(path)
    expect(await screen.findByText('kamida 10 ta yaroqli ketma-ket interval')).toBeTruthy()
  })

  it('keeps descriptive statistics apart from estimates and from what could not be identified', async () => {
    const parameter = (id: string, label: string, status: string) => ({
      parameter_id: id, component: 'price_behavior', label_uz: label, value: status === 'not_identifiable' ? null : 1,
      unit: '%', method: 'm', source_dataset: 'retail_shelf', period_start: '2025-01-02', period_end: '2025-06-24',
      n_obs: 100, coverage: 1, uncertainty: null, validation: {}, model_version: 'market_dna/1.1.0', status, note_uz: null,
    })
    const profile = {
      entity_id: 'E1', dataset_id: 'retail_shelf', product_key: 'sugar', price_type: 'retail_shelf',
      window_start: '2025-01-02', window_end: '2025-06-24',
      parameters: [
        parameter('fx_long_run', 'Kurs ta’siri', 'not_identifiable'),
        parameter('wholesale_long_run', 'Ulgurji ta’sir', 'estimated'),
        parameter('volatility', 'O‘zgaruvchanlik', 'observed'),
      ],
    }
    stubApi((url) => (url.pathname.endsWith('/market-dna/E1') ? { body: [profile] } : routes(url)))
    renderAt(path)
    const text = (await screen.findByRole('table', { name: 'DNK parametrlari' })).textContent ?? ''
    const at = ['Tavsifiy statistika (kuzatilgan)', 'O‘zgaruvchanlik', 'Ekonometrik baholar', 'Ulgurji ta’sir', 'Aniqlab bo‘lmaydi', 'Kurs ta’siri'].map((t) => text.indexOf(t))
    expect(at.every((i) => i >= 0)).toBe(true)
    expect([...at].sort((a, b) => a - b)).toEqual(at) // each group's header before its own rows, in the groups' order
  })

  it('shows each parameter’s calculation, a different source by its label, and the coverage', async () => {
    const parameter = (id: string, method: string, source: string) => ({
      parameter_id: id, component: 'price_behavior', label_uz: id, value: 1, unit: '%', method, source_dataset: source,
      period_start: '2025-01-02', period_end: '2025-06-24', n_obs: 100, coverage: 0.626, uncertainty: null,
      validation: {}, model_version: 'market_dna/1.1.0', status: 'observed', note_uz: null,
    })
    const profile = {
      entity_id: 'E1', dataset_id: 'retail_shelf', product_key: 'sugar', price_type: 'retail_shelf',
      window_start: '2025-01-02', window_end: '2025-06-24',
      parameters: [
        parameter('volatility', 'Δlog standart og‘ishi', 'retail_shelf'),
        parameter('level_vs_benchmark', 'mediana bilan log farq', 'siat_retail'),
      ],
    }
    stubApi((url) => (url.pathname.endsWith('/market-dna/E1') ? { body: [profile] } : routes(url)))
    renderAt(path)
    expect(await screen.findByText('Δlog standart og‘ishi')).toBeTruthy() // its own dataset: no source line
    expect(screen.getByText('mediana bilan log farq · manba: SIAT chakana narxlari')).toBeTruthy()
    expect(screen.getByText('Qamrov: 62,6%')).toBeTruthy()
    expect(screen.queryByText(/siat_retail/)).toBeNull() // never the raw id
  })

  it('marks the profile with the history’s stale flag and says when its window is older', async () => {
    const profile = {
      entity_id: 'E1', dataset_id: 'retail_shelf', product_key: 'sugar', price_type: 'retail_shelf',
      window_start: '2025-01-02', window_end: '2025-05-30', parameters: [],
    }
    stubApi((url) =>
      url.pathname.endsWith('/market-dna/E1')
        ? { body: [profile] }
        : url.pathname.endsWith('/decision-history')
          ? { body: history({ stale: true, stale_reason_uz: 'Oxirgi kuzatuv eski.' }) }
          : routes(url),
    )
    renderAt(path)
    expect(await screen.findByText(/qarorlar tarixi 24\.06\.2025 gacha/)).toBeTruthy() // the window ends 30 May
    expect(screen.getAllByText('eskirgan').length).toBeGreaterThan(1) // the history's as-of and the profile's
  })
})
