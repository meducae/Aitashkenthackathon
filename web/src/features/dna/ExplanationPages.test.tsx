// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { configure, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import ExplanationPage from './ExplanationPage'
import ExplanationRequestPage from './ExplanationRequestPage'
import { DATASETS, explanationRun, unitsResult } from './fixtures.test-helpers'

// ECharts cannot draw in jsdom: the chart is a labelled image here; the blocks' tables stay real.
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: ({ title }: { title: string }) => <div role="img" aria-label={title} />,
}))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))

configure({ asyncUtilTimeout: 5000 }) // the full suite runs in parallel: two requests and a navigation can take seconds
beforeAll(() => installLayoutStubs())
afterEach(() => {
  vi.unstubAllGlobals()
  permissions.clear()
})

interface Call {
  url: URL
  method: string
  body: unknown
}
type Handler = (call: Call) => { status?: number; body: unknown }

function stubApi(handler: Handler) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const call = {
        url: new URL(input, 'http://localhost'),
        method: (init?.method ?? 'GET').toUpperCase(),
        body: typeof init?.body === 'string' ? JSON.parse(init.body) : null,
      }
      calls.push(call)
      const { status = 200, body } = handler(call)
      return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}

const notFound = (detail: string) => ({ status: 404, body: { title: 'Not found', status: 404, detail, code: 'not_found' } })

function api(run = explanationRun(), post: (call: Call) => { status?: number; body: unknown } = () => ({ body: run })): Handler {
  return (call) => {
    const p = call.url.pathname
    if (p.endsWith('/observations/datasets')) return { body: DATASETS }
    if (p.endsWith('/market-dna/units')) return { body: unitsResult() }
    if (p.endsWith('/price-explanations') && call.method === 'POST') return post(call)
    if (p.endsWith('/price-explanations')) return { body: { items: [], total: 0, limit: 10, offset: 0 } }
    if (p.endsWith(`/price-explanations/${run.id}`)) return { body: run }
    return notFound(p)
  }
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/narx-izohi" element={<ExplanationRequestPage />} />
          <Route path="/narx-izohi/:explanationId" element={<ExplanationPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const PREFILLED = '/narx-izohi?dataset=retail_shelf&product=sugar&entity=E1&start=2025-04-01&end=2025-04-01'

describe('ExplanationRequestPage', () => {
  it('sends the prefilled request with the default drivers and opens the stored run', async () => {
    const calls = stubApi(api())
    renderAt(PREFILLED)
    const submit = await screen.findByRole('button', { name: 'Izohlash' })
    await waitFor(() => expect(submit.hasAttribute('disabled')).toBe(false))
    fireEvent.click(submit)
    expect(await screen.findByRole('heading', { level: 1, name: 'Do‘kon 1: narx izohi' })).toBeTruthy()
    const post = calls.find((c) => c.method === 'POST')!
    expect(post.body).toEqual({
      dataset_id: 'retail_shelf',
      product_key: 'sugar',
      entity_id: 'E1',
      price_type: null,
      event_start: '2025-04-01',
      event_end: '2025-04-01',
      drivers: ['usd_uzs', 'wholesale_price', 'seasonality', 'common_market_shock'],
    })
  })

  it('turns price_type_required into a choice of the product’s own types', async () => {
    let attempt = 0
    const calls = stubApi(
      api(explanationRun(), () => {
        attempt += 1
        return attempt === 1
          ? {
              status: 422,
              // engine.py: the explanation's 422 names the types price_types
              body: { title: 'Unprocessable', status: 422, detail: 'Bir nechta narx turi bor', code: 'price_type_required', price_types: 'initial_offered, retail_shelf' },
            }
          : { body: explanationRun() }
      }),
    )
    renderAt(PREFILLED)
    fireEvent.click(await screen.findByRole('button', { name: 'Izohlash' }))
    expect(await screen.findByText('Narx turini tanlang')).toBeTruthy()
    expect(screen.queryByText('Izoh hisoblanmadi')).toBeNull()
    expect(screen.getByRole('button', { name: 'initial_offered' })).toBeTruthy() // not in the dataset's labels
    fireEvent.click(screen.getByRole('button', { name: 'Javon narxi' }))
    await waitFor(() => expect(screen.queryByText('Narx turini tanlang')).toBeNull())
    fireEvent.click(screen.getByRole('button', { name: 'Izohlash' }))
    await screen.findByRole('heading', { level: 1, name: 'Do‘kon 1: narx izohi' })
    expect(calls.filter((c) => c.method === 'POST').map((c) => (c.body as { price_type: string | null }).price_type)).toEqual([
      null,
      'retail_shelf',
    ])
  })

  it('lists the mode’s stored runs from every dataset, decomposed first, each opening its run', async () => {
    const stored = (id: string, over: object = {}) => ({
      id, created_at: '2026-12-03T14:26:00Z', dataset_id: 'retail_shelf', dataset_label: 'Do‘kon javon narxlari',
      data_class: 'estimated_parameters', demo: false, product_key: 'sugar', entity_id: 'E1', entity_label: 'Do‘kon 1',
      price_type: 'retail_shelf', event_start: '2025-04-01', event_end: '2025-04-01', observed_change_pct: 8,
      expected_change_pct: 1.2, decomposition_valid: true, attribution_defensible: true, snapshot_id: 's',
      model_version: 'price_explanation/1.1.0', ...over,
    })
    const runs = [
      stored('run-new', { created_at: '2026-12-04T05:00:00Z', decomposition_valid: false, expected_change_pct: null }),
      stored('run-1'),
      stored('run-s', { data_class: 'synthetic_evaluation' }),
      stored('run-m', { entity_id: null, entity_label: null, created_at: '2026-12-03T10:00:00Z' }),
      stored('run-siat', { dataset_id: 'siat_retail', dataset_label: 'SIAT chakana narxlari', created_at: '2026-12-02T09:00:00Z' }),
    ]
    stubApi((call) => {
      if (!call.url.pathname.endsWith('/price-explanations') || call.method !== 'GET') return api()(call)
      const items = runs.filter((r) => r.dataset_id === call.url.searchParams.get('dataset_id'))
      return { body: { items, total: items.length, limit: 10, offset: 0 } }
    })
    renderAt('/narx-izohi?dataset=retail_shelf&product=sugar')
    const table = await screen.findByRole('table', { name: 'Saqlangan izohlar' })
    // Decomposed runs first, newest first, from every observed dataset; the sample's run is not listed outside
    // evaluation mode; a market run reads «Bozor qatori»; each row names its dataset.
    expect(within(table).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual([
      '/narx-izohi/run-1', '/narx-izohi/run-m', '/narx-izohi/run-siat', '/narx-izohi/run-new',
    ])
    expect(within(table).getByText('Bozor qatori')).toBeTruthy()
    expect(within(table).getByText('SIAT chakana narxlari')).toBeTruthy()
  })

  it('says when the mode has no stored runs yet', async () => {
    stubApi(api())
    renderAt('/narx-izohi?dataset=retail_shelf&product=sugar')
    expect(await screen.findByText('Bu rejimda saqlangan izoh hali yo‘q.')).toBeTruthy()
  })

  it('names products by their Uzbek label in the product select, never the source’s own text', async () => {
    const uzex = [{
      ...DATASETS[0],
      product_keys: [{
        product_key: 'ammonium_nitrate~1', label: 'Ammiak selitrasi · marki «B»', spec_label: 'Аммиачная селитра марки «Б»',
        source_label: 'Аммиачная селитра марки «Б»', label_basis: 'transliteration',
      }],
    }]
    stubApi((call) => (call.url.pathname.endsWith('/observations/datasets') ? { body: uzex } : api()(call)))
    renderAt('/narx-izohi')
    expect((await screen.findAllByText('Ammiak selitrasi · marki «B»')).length).toBeGreaterThan(0)
    expect(screen.queryByText('Аммиачная селитра марки «Б»')).toBeNull()
  })

  it('says an event key it cannot open, and puts no other event in its place', async () => {
    stubApi(api())
    renderAt('/narx-izohi?event=episode:zzz')
    expect(await screen.findByText('Hodisa havolasi ochilmadi')).toBeTruthy()
    expect(screen.getByText(/«episode:zzz» bu sahifada ochilmaydi/)).toBeTruthy()
  })

  it('offers the sample registry only in evaluation mode', async () => {
    const calls = stubApi(api())
    const first = renderAt('/narx-izohi')
    expect(await screen.findAllByText('Do‘kon javon narxlari')).toBeTruthy()
    expect(screen.queryByText('Tashkilotchi namunasi')).toBeNull()
    first.unmount()
    renderAt('/narx-izohi?eval=1')
    expect((await screen.findAllByText('Tashkilotchi namunasi')).length).toBeGreaterThan(0)
    await waitFor(() =>
      expect(calls.some((c) => c.url.pathname.endsWith('/units') && c.url.searchParams.get('dataset_id') === 'uzex_registry_sample')).toBe(true),
    )
  })

  it('runs on the labelled synthetic sample when the snapshot has no observed dataset (decision 53)', async () => {
    const calls = stubApi((call) =>
      call.url.pathname.endsWith('/observations/datasets') ? { body: [DATASETS[2]] } : api()(call),
    )
    renderAt('/narx-izohi?product=sugar&start=2025-04-01&end=2025-04-01')
    expect((await screen.findAllByText('Tashkilotchi namunasi')).length).toBeGreaterThan(0)
    const toggle = screen.getByRole('switch')
    expect(toggle.hasAttribute('disabled') || toggle.getAttribute('aria-disabled') === 'true').toBe(true)
    const submit = screen.getByRole('button', { name: 'Izohlash' })
    await waitFor(() => expect(submit.hasAttribute('disabled')).toBe(false))
    fireEvent.click(submit)
    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true))
    expect((calls.find((c) => c.method === 'POST')!.body as { dataset_id: string }).dataset_id).toBe('uzex_registry_sample')
  })

  it('defaults the event window to the dataset’s last observed period, so the request runs at once', async () => {
    const calls = stubApi(api())
    renderAt('/narx-izohi?dataset=retail_shelf&product=sugar')
    const submit = await screen.findByRole('button', { name: 'Izohlash' })
    await waitFor(() => expect(submit.hasAttribute('disabled')).toBe(false))
    fireEvent.click(submit)
    await screen.findByRole('heading', { level: 1, name: 'Do‘kon 1: narx izohi' })
    const body = calls.find((c) => c.method === 'POST')!.body as { event_start: string; event_end: string }
    expect([body.event_start, body.event_end]).toEqual(['2025-06-24', '2025-06-24']) // coverage_end of the fixture
  })

  it('withholds a request whose window ends before it starts', async () => {
    const calls = stubApi(api())
    renderAt('/narx-izohi?dataset=retail_shelf&product=sugar&start=2025-04-08&end=2025-04-01')
    expect(await screen.findByText(/boshi oxiridan keyin bo‘lmasligi kerak/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Izohlash' }).hasAttribute('disabled')).toBe(true)
    expect(calls.some((c) => c.method === 'POST')).toBe(false)
  })
})

describe('ExplanationPage', () => {
  it('shows the movement, the evidence per factor, the path, the missing evidence and the model check', async () => {
    stubApi(api())
    renderAt('/narx-izohi/run-1')
    expect(await screen.findByRole('heading', { level: 1, name: 'Do‘kon 1: narx izohi' })).toBeTruthy()
    expect(screen.getByText('+8,0%')).toBeTruthy()
    expect(screen.getByText(/95 % prognoz oralig‘i: −0,8% … \+3,2%/)).toBeTruthy()
    expect(screen.getByText(/ustama yoki kelishuv ehtimoli emas/)).toBeTruthy()

    const factors = screen.getByRole('table', { name: 'Omillar va dalil holati' })
    const fx = within(factors).getByRole('row', { name: /USD\/UZS rasmiy kursi/ })
    expect(within(fx).getByText('Mavjud ma’lumot tasdiqlaydi')).toBeTruthy()
    expect(within(fx).getByText('+1,09%')).toBeTruthy()
    expect(within(factors).getByText(/kichik hissa/)).toBeTruthy()
    expect(within(factors).getByText(/mos sinfdagi ulgurji yoki birja narxi yo‘q/)).toBeTruthy()

    const path = screen.getByRole('table', { name: 'Kuzatilgan va kutilgan yo‘l' })
    expect(within(path).getAllByRole('row')).toHaveLength(3) // header, base, event period
    expect(within(path).getByText(/baza/)).toBeTruthy()

    const missing = screen.getByRole('heading', { name: 'Qo‘shimcha dalil kerak' }).closest('section')!
    expect(within(missing).getByText(/xarid narxlari manbasi ulanmagan/)).toBeTruthy()
    expect(within(missing).getByText('Ulgurji (birja) narx')).toBeTruthy()

    // Directive 09 §10: every model on the driver model's own origins, relative to it, with a one-SE verdict.
    const compared = screen.getByRole('table', { name: 'Modellar taqqoslovi' })
    const drift = within(compared).getByRole('row', { name: /Faqat drift/ })
    expect(within(drift).getByText('+22%')).toBeTruthy()
    expect(within(drift).getByText('omillar modeli aniqroq')).toBeTruthy()
    expect(within(within(compared).getByRole('row', { name: /O‘zgarishsiz/ })).getByText('farq bir standart xato ichida')).toBeTruthy()
    const naive = within(compared).getByRole('row', { name: /Mavsumiy naive/ })
    expect(within(naive).getByText('baholanmadi')).toBeTruthy()
    expect(within(naive).getByText(/52 davr/)).toBeTruthy()
    expect(screen.getByText('OWN-B')).toBeTruthy()
    // The path chart from the same run, and the waterfall beside the model check.
    expect(within(screen.getByRole('region', { name: 'Kuzatilgan va kutilgan yo‘l' })).getAllByRole('img').length).toBeGreaterThan(0)
    expect(screen.queryByText('Namuna maʼlumot')).toBeNull() // observed data carries no demo badge
    expect(within(screen.getByRole('region', { name: 'Omillar hissasi' })).getAllByRole('img').length).toBeGreaterThan(0)
  })

  it('states a run without a valid decomposition and shows no expected value', async () => {
    const run = explanationRun({
      decomposition_valid: false,
      expected_change_pct: null,
      residual_change_pct: null,
      prediction_interval: null,
      diagnostics: { reason: 'o‘qitish davrlari 24 tadan kam' },
      model_comparison: [], // no model, nothing compared
      limitations: ['Narx o‘zgarishi tarkibiy qismlarga ajratilmadi: o‘qitish davrlari 24 tadan kam.'],
    })
    stubApi(api(run))
    renderAt('/narx-izohi/run-1')
    expect(await screen.findByText('Narx o‘zgarishi tarkibiy qismlarga ajratilmadi')).toBeTruthy()
    const figure = (label: string) => screen.getByText(label).nextElementSibling?.textContent
    expect(figure('Model kutgan o‘zgarish')).toBe('—')
    expect(figure('Tushuntirilmagan qoldiq')).toBe('—')
    expect(figure('Kuzatilgan o‘zgarish')).toBe('+8,0%')
    expect(screen.getByText('prognoz oralig‘i yo‘q')).toBeTruthy()
    expect(screen.getByText('Xronologik tekshiruv natijasi yo‘q: o‘qitish davrlari 24 tadan kam')).toBeTruthy()
    expect(screen.queryByRole('region', { name: 'Omillar hissasi' })).toBeNull() // no waterfall without a valid decomposition
  })

  it('withholds the waterfall when the drivers do not beat drift, and says why in its place', async () => {
    const note = 'Omillar modeli namunadan tashqari prognozda faqat drift modelidan bir standart xatodan ortiq aniqroq emas.'
    stubApi(api(explanationRun({ attribution_defensible: false, attribution_note_uz: note, limitations: [note] })))
    renderAt('/narx-izohi/run-1')
    const region = await screen.findByRole('region', { name: 'Omillar hissasi' })
    expect(within(region).queryByRole('img')).toBeNull()
    expect(within(region).getByText('Omillar bo‘yicha taqsimot ko‘rsatilmaydi')).toBeTruthy()
    expect(screen.getByRole('table', { name: 'Kuzatilgan va kutilgan yo‘l' })).toBeTruthy() // the expected path stays
  })

  it('withholds a run on generated demo data: it serves simulation and evaluation only', async () => {
    stubApi(api(explanationRun({ context: { dataset_id: 'demo_retail', dataset_label: 'Namuna chakana', provenance: 'synthetic_evaluation', demo: true } })))
    renderAt('/narx-izohi/run-1?eval=1')
    expect(await screen.findByText('Sintetik demo maʼlumotlar faqat simulyatsiya va baholashda ishlatiladi.')).toBeTruthy()
    expect(screen.queryByText('Kuzatilgan o‘zgarish')).toBeNull()
  })

  it('keeps the earlier skill line for runs stored before the comparison', async () => {
    stubApi(api(explanationRun({ model_comparison: [] })))
    renderAt('/narx-izohi/run-1')
    expect(await screen.findByText(/faqat drift prognozidan 18,0% aniqroq/)).toBeTruthy()
  })

  it('shows a sample run only in evaluation mode and a simulation never', async () => {
    stubApi(api(explanationRun({ context: { dataset_id: 'uzex_registry_sample', dataset_label: 'Tashkilotchi namunasi', provenance: 'synthetic_evaluation', demo: false } })))
    const first = renderAt('/narx-izohi/run-1')
    expect(await screen.findByText('Sintetik baholash maʼlumoti')).toBeTruthy()
    expect(screen.queryByText('Kuzatilgan o‘zgarish')).toBeNull()
    expect(screen.queryByText(/Do‘kon 1/)).toBeNull() // nothing of a withheld run is named, not even in the breadcrumb
    expect(document.title).toBe('Narx izohi')
    expect(screen.getByRole('link', { name: 'Baholash rejimida ochish' }).getAttribute('href')).toBe('/narx-izohi/run-1?eval=1')
    first.unmount()
    const second = renderAt('/narx-izohi/run-1?eval=1')
    expect(await screen.findByText('Kuzatilgan o‘zgarish')).toBeTruthy()
    second.unmount()
    vi.unstubAllGlobals()
    stubApi(api(explanationRun({ context: { dataset_id: 'sim', dataset_label: 'Simulyatsiya', provenance: 'simulation_output', demo: false } })))
    renderAt('/narx-izohi/run-1?eval=1')
    expect(await screen.findByText('Bu bo‘limda ko‘rsatilmaydi')).toBeTruthy()
    expect(screen.queryByText('Kuzatilgan o‘zgarish')).toBeNull()
  })

  it('keeps an observed run out of evaluation mode, with a link back', async () => {
    stubApi(api())
    renderAt('/narx-izohi/run-1?eval=1')
    expect(await screen.findByText('Kuzatilgan maʼlumot')).toBeTruthy()
    expect(screen.queryByText('Kuzatilgan o‘zgarish')).toBeNull()
    expect(screen.getByRole('link', { name: 'Kuzatilgan narxlar bilan ochish' }).getAttribute('href')).toBe('/narx-izohi/run-1')
  })

  it('shows a run on observed prices, which the server stores as estimated_parameters, under the estimate badge', async () => {
    stubApi(api()) // the fixture's class is the server's: estimated_parameters
    const first = renderAt('/narx-izohi/run-1')
    expect(await screen.findByText('Kuzatilgan o‘zgarish')).toBeTruthy()
    expect(screen.getAllByText('Baholangan').length).toBeGreaterThan(0)
    expect(screen.queryByText('Bu bo‘limda ko‘rsatilmaydi')).toBeNull()
    first.unmount()
    vi.unstubAllGlobals()
    // A run that carries its observed input class shows the same way.
    stubApi(api(explanationRun({ context: { dataset_id: 'retail_shelf', dataset_label: 'Do‘kon javon narxlari', provenance: 'observed_authorized', demo: false } })))
    renderAt('/narx-izohi/run-1')
    expect(await screen.findByText('Kuzatilgan o‘zgarish')).toBeTruthy()
  })

  it('states the sum check, and withholds the waterfall when the contributions do not add up', async () => {
    stubApi(api())
    const first = renderAt('/narx-izohi/run-1')
    expect(await screen.findByText('Yig‘indi tekshiruvi (log punkt)')).toBeTruthy()
    expect(screen.queryByText('Hissalar yig‘indisi mos kelmadi')).toBeNull()
    first.unmount()
    vi.unstubAllGlobals()
    const run = explanationRun()
    stubApi(api(explanationRun({ factors: run.factors.filter((f) => f.factor !== 'usd_uzs') })))
    renderAt('/narx-izohi/run-1')
    expect(await screen.findByText('Hissalar yig‘indisi mos kelmadi')).toBeTruthy()
    expect(screen.getByText(/mos emas/)).toBeTruthy()
  })

  it('names the model in the model check, with the raw id only as its tooltip', async () => {
    stubApi(api(explanationRun({ model_version: 'price_explanation/1.1.0' })))
    renderAt('/narx-izohi/run-1')
    const check = await screen.findByRole('region', { name: 'Model tekshiruvi' })
    expect(within(check).getByText('Narx izohi modeli 1.1.0').getAttribute('title')).toBe('price_explanation/1.1.0')
    expect(within(check).queryByText('price_explanation/1.1.0')).toBeNull()
  })

  it('reads in order on a narrow screen: path, contributions, factors, model check, missing evidence', async () => {
    stubApi(api())
    renderAt('/narx-izohi/run-1')
    await screen.findByText('Kuzatilgan o‘zgarish')
    const order = ['Kuzatilgan va kutilgan yo‘l', 'Omillar hissasi', 'Omillar va dalil holati', 'Model tekshiruvi', 'Qo‘shimcha dalil kerak']
    const texts = screen.getAllByRole('heading').map((h) => h.textContent?.trim() ?? '')
    const at = order.map((title) => texts.findIndex((t) => t.startsWith(title)))
    expect(at.every((i) => i >= 0)).toBe(true) // every panel is there
    expect([...at].sort((a, b) => a - b)).toEqual(at) // in this document order, which is the stacking order
  })

  it('titles a run without a unit as the market series', async () => {
    stubApi(api(explanationRun({ entity_label: null })))
    renderAt('/narx-izohi/run-1')
    expect(await screen.findByRole('heading', { level: 1, name: 'Bozor qatori: narx izohi' })).toBeTruthy()
  })

  it('names the product by its dataset label in the eyebrow, not by its key', async () => {
    stubApi(api())
    renderAt('/narx-izohi/run-1')
    expect(await screen.findByText(/^Shakar · /)).toBeTruthy()
    expect(screen.queryByText(/^sugar · /)).toBeNull()
  })

  it('names the source its terms require on the run page (decision 54)', async () => {
    const uzex = [{ ...DATASETS[0], source_url: 'https://www.uzex.uz/Trade/OffersMonitoring' }, ...DATASETS.slice(1)]
    stubApi((call) => (call.url.pathname.endsWith('/observations/datasets') ? { body: uzex } : api()(call)))
    renderAt('/narx-izohi/run-1')
    expect((await screen.findByRole('link', { name: 'www.uzex.uz' })).getAttribute('href')).toBe('https://www.uzex.uz/Trade/OffersMonitoring')
  })

  it('links the source only for observed data, never for the organizer’s synthetic sample (decision 54)', async () => {
    const datasets = [...DATASETS, { ...DATASETS[0], dataset_id: 'uzex_registry_sample', source_url: 'https://www.uzex.uz/Trade/OffersMonitoring' }]
    const run = api(explanationRun({ context: { dataset_id: 'uzex_registry_sample', dataset_label: 'Tashkilotchi namunasi', provenance: 'synthetic_evaluation', demo: false } }))
    stubApi((call) => (call.url.pathname.endsWith('/observations/datasets') ? { body: datasets } : run(call)))
    renderAt('/narx-izohi/run-1?eval=1')
    expect(await screen.findByText('Kuzatilgan o‘zgarish')).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'www.uzex.uz' })).toBeNull()
  })

  it('says when the run does not exist', async () => {
    stubApi(api())
    renderAt('/narx-izohi/nope')
    expect(await screen.findByText('Izoh topilmadi')).toBeTruthy()
  })
})
