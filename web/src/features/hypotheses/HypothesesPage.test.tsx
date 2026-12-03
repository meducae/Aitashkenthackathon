// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { configure, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { ACTIONS, CASE, EVALUATION, EVENT, explanation, GRAPH, MATRIX, oe, row, RUN } from './fixtures.test-helpers'
import { ApiProblem } from '../../api/client'
import { isServiceMissing } from './api'
import HypothesesPage from './HypothesesPage'
import { ProblemNotice } from './parts'
import { HypothesisSummary } from './summary'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: ({ title }: { title: string }) => <div role="img" aria-label={title} />,
}))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  permissions.add('cases.edit')
})
afterEach(() => vi.unstubAllGlobals())

type Answer = { status?: number; body: unknown }
const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 100, offset: 0 })
type Routes = Record<string, Answer | ((url: URL, init?: RequestInit) => Answer)>

/** Answers by path; anything unlisted is a 404 problem, so an unexpected request shows up as a failure. */
function stubApi(routes: Routes) {
  const calls: { url: URL; init?: RequestInit }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const url = new URL(input, 'http://localhost')
      calls.push({ url, init })
      const r = routes[`${init?.method ?? 'GET'} ${url.pathname}`]
      const { status = 200, body } = typeof r === 'function' ? r(url, init) : (r ?? { status: 404, body: { title: 'Topilmadi', status: 404, detail: url.pathname, code: 'not_found' } })
      return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' } })
    }),
  )
  return calls
}

/** The page loads several queries: wait on states, not on the 1 s default (slow under full-suite load). */
const WAIT = { timeout: 5000 }
configure({ asyncUtilTimeout: 5000 })

/** FastAPI's answer to a path no router serves (the hypotheses API not deployed yet). */
const ROUTE_MISSING: Answer = { status: 404, body: { title: 'Not Found', status: 404, detail: 'Not Found', code: 'not_found' } }

const BASE: Routes = {
  'GET /api/v1/cases/case-1': { body: CASE },
  'GET /api/v1/cases/case-1/market-events': { body: page([EVENT]) },
  'GET /api/v1/cases/case-1/hypothesis-records': { body: page([]) },
  'GET /api/v1/cases/case-1/hypotheses': { body: MATRIX },
  'GET /api/v1/cases/case-1/market-events/ev-1/observed-expected': { body: oe(true) },
  'GET /api/v1/price-explanations/expl-1': { body: explanation(true) },
  'GET /api/v1/cases/case-1/evidence-graph': { body: GRAPH },
  'GET /api/v1/cases/case-1/recommended-actions': { body: ACTIONS },
  'GET /api/v1/hypothesis-evaluations/eval-H01': { body: EVALUATION },
  'GET /api/v1/hypotheses/registry': { body: [] },
}

function renderPage(path = '/tekshiruvlar/case-1/gipotezalar') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/tekshiruvlar/:caseId/gipotezalar" element={<HypothesesPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('HypothesesPage', () => {
  it('shows the event, both status dimensions per hypothesis and no probability anywhere', async () => {
    stubApi(BASE)
    renderPage()
    const matrix = await screen.findByRole('region', { name: 'Gipotezalar jadvali' }, WAIT)
    const rows = within(matrix).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(5)
    // The event's rise carries the market's up colour; the sign stays in the text.
    expect(screen.getAllByText('+12,00%').every((e) => e.getAttribute('data-direction') === 'up')).toBe(true)
    const h03 = rows.find((r) => r.textContent?.includes('H03')) as HTMLElement
    expect(within(h03).getByText('Ma’lumot yetarli emas')).toBeTruthy()
    // No assessment for a hypothesis that was not evaluated: missing data is not evidence against it.
    expect(within(h03).getByText('Baho yo‘q')).toBeTruthy()
    expect(h03.textContent).toContain('Rasmiy ISN qatori · Ochiq manba bor, yuklanmagan')
    // The next step comes from the action engine's queue, which loads alongside the matrix.
    expect(await within(h03).findByText('Rasmiy ISN qatorini yuklash')).toBeTruthy()
    // Two supported explanations are named together, not reduced to one.
    expect(screen.getByText('Bir nechta tushuntirish bir vaqtda qo‘llab-quvvatlanadi')).toBeTruthy()
    // Shared evidence is counted once and marked.
    const h01 = rows.find((r) => r.textContent?.includes('H01')) as HTMLElement
    expect(within(h01).getByText('(1 umumiy)')).toBeTruthy()
    expect(screen.getByText('Test mahsulot · Test spetsifikatsiya')).toBeTruthy()
    expect(document.body.textContent).not.toMatch(/ehtimollik\s*\d|\d+\s*% ishonch|confidence/i)
  })

  it('uses red only for the failed evaluation', async () => {
    stubApi(BASE)
    renderPage()
    const matrix = await screen.findByRole('region', { name: 'Gipotezalar jadvali' }, WAIT)
    const critical = matrix.querySelectorAll('[data-tone="critical"]')
    expect(critical).toHaveLength(1)
    expect(critical[0].textContent).toContain('Hisob xatosi')
  })

  it('filters the matrix by assessment', async () => {
    stubApi(BASE)
    renderPage()
    const matrix = await screen.findByRole('region', { name: 'Gipotezalar jadvali' }, WAIT)
    fireEvent.click(screen.getByRole('radio', { name: /Hal qilinmagan \(2\)/ }))
    await waitFor(() => expect(within(matrix).getAllByRole('row')).toHaveLength(3))
  })

  it('opens a hypothesis in the inspector with its shared evidence and source rows', async () => {
    const calls = stubApi({
      ...BASE,
      'GET /api/v1/sources/lineage': {
        status: 404,
        body: { title: 'Topilmadi', status: 404, detail: 'x', code: 'observation_not_found' },
      },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: /H01 Umumiy ulgurji xarajat shoki: batafsil/ }, WAIT))
    const inspector = await screen.findByRole('region', { name: /Dalillar inspektori/ })
    expect(await within(inspector).findByText('Hodisa kuzatuvlari')).toBeTruthy()
    expect(within(inspector).getByText('Mustaqil emas')).toBeTruthy()
    expect(within(inspector).getAllByRole('button', { name: 'H02' }).length).toBeGreaterThan(0)
    fireEvent.click(within(inspector).getByRole('button', { name: /Manba qatorlari \(2\)/ }))
    await waitFor(() => expect(calls.some((c) => c.url.pathname === '/api/v1/sources/lineage' && c.url.searchParams.get('dataset_id') === 'test_dataset')).toBe(true))
  })

  it('shows the investigation flow with counts from the loaded data', async () => {
    stubApi(BASE)
    renderPage()
    const flow = await screen.findByRole('navigation', { name: 'Tekshiruv oqimi' }, WAIT)
    await waitFor(() => expect(within(flow).getByRole('link', { name: new RegExp(`^${MATRIX.rows.length}\\s*Gipotezalar$`) })).toBeTruthy(), WAIT)
    expect(within(flow).getByRole('link', { name: /Keyingi qadam/ }).getAttribute('href')).toBe('#harakatlar')
  })

  it('does not carry a cancelled review note over to the next review', async () => {
    stubApi(BASE)
    renderPage()
    const queue = await screen.findByRole('list', { name: 'Dalil so‘rovlari' }, WAIT)
    const first = queue.children[0] as HTMLElement
    fireEvent.click(within(first).getByRole('button', { name: 'So‘ralgan' }))
    let dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByRole('textbox', { name: 'Izoh' }), { target: { value: 'qoralama' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Bekor qilish' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    fireEvent.click(within(first).getByRole('button', { name: 'So‘ralgan' }))
    dialog = await screen.findByRole('dialog')
    expect((within(dialog).getByRole('textbox', { name: 'Izoh' }) as HTMLTextAreaElement).value).toBe('')
  })

  it('opens the counterfactual laboratory from the inspector as a separate drawer labelled as simulation', async () => {
    stubApi(BASE)
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: /H01 Umumiy ulgurji xarajat shoki: batafsil/ }, WAIT))
    const inspector = await screen.findByRole('region', { name: /Dalillar inspektori/ })
    expect(screen.queryByRole('dialog')).toBeNull()
    fireEvent.click(await within(inspector).findByRole('button', { name: 'Kontrfaktual laboratoriya' }, WAIT))
    const drawer = await screen.findByRole('dialog')
    expect(within(drawer).getByText(/simulyatsiya/)).toBeTruthy()
    expect(await within(drawer).findByText(/simulyator bu mexanizmni takrorlay olmaydi/, undefined, WAIT)).toBeTruthy()
  })

  it('draws the expected interval and the waterfall only when the model supports them', async () => {
    stubApi(BASE)
    renderPage()
    expect(await screen.findByRole('img', { name: /Kutilgan o‘zgarish \+2,0%/ })).toBeTruthy()
    expect(await screen.findByRole('img', { name: /omillarga ajratilishi/ })).toBeTruthy()
  })

  it('says why there is no expected price, and draws no waterfall for an invalid decomposition', async () => {
    stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1/market-events/ev-1/observed-expected': { body: oe(false) },
    })
    renderPage()
    expect(await screen.findByText('Moslash oynasida kuzatuvlar yetarli emas.')).toBeTruthy()
    expect(screen.queryByRole('img', { name: /Kutilgan o‘zgarish/ })).toBeNull()
    // Without a model there is no explanation run to decompose.
    expect(screen.getByText(/narx izohi modeli ishga tushirilmagan/)).toBeTruthy()
  })

  it('compares factors without a waterfall when the decomposition is not valid', async () => {
    stubApi({ ...BASE, 'GET /api/v1/price-explanations/expl-1': { body: explanation(false) } })
    renderPage()
    expect(await screen.findByText('Narx o‘zgarishi omillarga ajratilmadi')).toBeTruthy()
    expect(screen.queryByRole('img', { name: /omillarga ajratilishi/ })).toBeNull()
    expect(screen.getByRole('region', { name: 'Omillar taqqoslanishi' })).toBeTruthy()
  })

  it('shows evidence requests in rank order with their review state', async () => {
    stubApi(BASE)
    renderPage()
    const queue = await screen.findByRole('list', { name: 'Dalil so‘rovlari' }, WAIT)
    const items = [...queue.children] as HTMLElement[]
    expect(items.map((li) => li.firstElementChild?.textContent)).toEqual(['Navbat 1', 'Navbat 2'])
    expect(within(items[1]).getByText('So‘ralgan')).toBeTruthy()
  })

  it('records a review step with a note through the API', async () => {
    const calls = stubApi({
      ...BASE,
      'POST /api/v1/evidence-requests/req-1/review': (_u, init) => ({ body: { ...ACTIONS.evidence_requests[1], review_status: JSON.parse(String(init?.body)).to } }),
    })
    renderPage()
    const queue = await screen.findByRole('list', { name: 'Dalil so‘rovlari' }, WAIT)
    const first = queue.children[0] as HTMLElement
    fireEvent.click(within(first).getByRole('button', { name: 'So‘ralgan' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByRole('textbox', { name: 'Izoh' }), { target: { value: 'Rasmiy so‘rov yuborildi' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Qayd etish' }))
    await waitFor(() => expect(calls.some((c) => c.init?.method === 'POST')).toBe(true))
    const post = calls.find((c) => c.init?.method === 'POST')
    expect(post?.url.pathname).toBe('/api/v1/evidence-requests/req-1/review')
    expect(JSON.parse(String(post?.init?.body))).toEqual({ to: 'requested', note: 'Rasmiy so‘rov yuborildi', evidence_id: null })
  })

  it('labels a retrospective run and evaluation, never as a real-time result', async () => {
    stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1/hypotheses': {
        body: { ...MATRIX, run: { ...RUN, retrospective: true, retrospective_reasons_uz: ['narx.stat.uz fayli: e’lon sanasi noma’lum'] }, rows: [row({ hypothesis_id: 'H01', retrospective: true })] },
      },
      'GET /api/v1/hypothesis-evaluations/eval-H01': { body: { ...EVALUATION, retrospective: true, retrospective_reasons_uz: [] } },
    })
    renderPage()
    const matrix = await screen.findByRole('region', { name: 'Gipotezalar jadvali' }, WAIT)
    // Every row is retrospective, so the run-level notice says it once instead of a badge per row.
    expect(within(matrix).queryByText('retrospektiv')).toBeNull()
    const region = screen.getByRole('region', { name: /Gipotezalar matritsasi/ })
    expect(within(region).getByText('Retrospektiv tahlil: real vaqt natijasi emas', { exact: false })).toBeTruthy()
    expect(within(region).getByText('Sabablar (1)')).toBeTruthy()
    expect(within(region).getByText('narx.stat.uz fayli: e’lon sanasi noma’lum')).toBeTruthy()
    expect(screen.getByText(/retrospektiv holat sanasi \(real vaqt emas\)/)).toBeTruthy()
    // The factor model ran on the same run, so region 5 is qualified too.
    expect(await within(screen.getByRole('region', { name: /Omillar tushuntirishi/ })).findByText(/Retrospektiv tahlil/, undefined, WAIT)).toBeTruthy()
    fireEvent.click(within(matrix).getByRole('button', { name: /H01 .*: batafsil/ }))
    const inspector = await screen.findByRole('region', { name: /Dalillar inspektori/ })
    // Without reasons from the engine the label still says why it is not real time.
    expect(await within(inspector).findByText('e’lon sanasi noma’lum')).toBeTruthy()
  })

  it('puts no retrospective notice on region 5 when no factor model ran', async () => {
    stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1/hypotheses': { body: { ...MATRIX, run: { ...RUN, retrospective: true, retrospective_reasons_uz: ['kechikkan fayl'] } } },
      'GET /api/v1/cases/case-1/market-events/ev-1/observed-expected': { body: oe(false) },
    })
    renderPage()
    expect(await screen.findByText(/narx izohi modeli ishga tushirilmagan/, undefined, WAIT)).toBeTruthy()
    expect(within(screen.getByRole('region', { name: /Omillar tushuntirishi/ })).queryByText(/Retrospektiv tahlil/)).toBeNull()
    expect(await within(await screen.findByRole('region', { name: /Gipotezalar matritsasi/ }, WAIT)).findByText(/Retrospektiv tahlil/, undefined, WAIT)).toBeTruthy()
  })

  it('uploads a document to the case, then attaches the record that references it', async () => {
    const calls = stubApi({
      ...BASE,
      'POST /api/v1/cases/case-1/attachments': { body: { id: 'att-9', kind: 'attachment', data_class: 'observed_public', title: 'Hisob-faktura', content_sha256: 'b'.repeat(64), media_type: 'application/pdf', created_at: '2026-12-02T09:00:00Z' } },
      'POST /api/v1/cases/case-1/hypothesis-records': { body: {} },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Dalil biriktirish' }, WAIT))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Sarlavha/ }), { target: { value: 'Hisob-faktura' } })
    const input = dialog.querySelector('input[type="file"]') as HTMLInputElement
    fireEvent.change(input, { target: { files: [new File(['%PDF'], 'faktura.pdf', { type: 'application/pdf' })] } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Biriktirish' }))
    await waitFor(() => expect(calls.some((c) => c.url.pathname.endsWith('/hypothesis-records') && c.init?.method === 'POST')).toBe(true))
    const upload = calls.find((c) => c.url.pathname === '/api/v1/cases/case-1/attachments')
    const form = upload?.init?.body
    expect(form).toBeInstanceOf(FormData)
    expect(form instanceof FormData ? form.get('data_class') : null).toBe('observed_public')
    const record = JSON.parse(String(calls.find((c) => c.url.pathname.endsWith('/hypothesis-records') && c.init?.method === 'POST')?.init?.body))
    expect(record).toMatchObject({ event_id: 'ev-1', title: 'Hisob-faktura', attachment_evidence_id: 'att-9', hypothesis_ids: ['H03'], verified: false, records: [] })
    expect(record).not.toHaveProperty('document')
  })

  it('references an attachment the case already holds without uploading again', async () => {
    const attachment = { id: 'att-1', kind: 'attachment', data_class: 'observed_public', title: 'Shartnoma', content_sha256: 'c'.repeat(64), media_type: 'application/pdf', created_at: '2026-12-01T09:00:00Z' }
    const calls = stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1': { body: { ...CASE, evidence: [attachment] } },
      'POST /api/v1/cases/case-1/hypothesis-records': { body: {} },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Dalil biriktirish' }, WAIT))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Sarlavha/ }), { target: { value: 'Shartnoma bandi' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Biriktirish' }))
    await waitFor(() => expect(calls.some((c) => c.init?.method === 'POST')).toBe(true))
    expect(calls.some((c) => c.url.pathname.endsWith('/attachments'))).toBe(false)
    expect(JSON.parse(String(calls.find((c) => c.init?.method === 'POST')?.init?.body)).attachment_evidence_id).toBe('att-1')
  })

  it('lists the event’s records and withdraws an active one with a reason', async () => {
    const record = {
      record_id: 'rec-1', case_id: 'case-1', event_id: 'ev-1', title: 'Xarid hisob-fakturasi', data_class: 'observed_public', hypothesis_ids: ['H01'],
      request_id: null, attachment_evidence_id: 'att-1', records: [], verified: true, verified_by: { id: 'u1', username: 't', display_name: 'Test tahlilchi' },
      verified_at: '2026-12-01T10:00:00Z', status: 'active', supersedes: null, superseded_by: null, withdrawn_reason: null, note: null,
      created_by: { id: 'u1', username: 't', display_name: 'Test tahlilchi' }, created_at: '2026-12-01T10:00:00Z',
    }
    const calls = stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1/hypothesis-records': { body: page([record, { ...record, record_id: 'rec-0', event_id: 'other-event', title: 'Boshqa hodisa' }]) },
      'POST /api/v1/hypothesis-records/rec-1/withdraw': { body: { ...record, status: 'withdrawn' } },
    })
    renderPage()
    const list = await screen.findByRole('region', { name: 'Tahlilchi yozuvlari' }, WAIT)
    expect(within(list).getAllByRole('row')).toHaveLength(2)
    expect(within(list).getByText(/Ha, Test tahlilchi/)).toBeTruthy()
    fireEvent.click(within(list).getByRole('button', { name: 'Qaytarib olish' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Sabab/ }), { target: { value: 'Noto‘g‘ri hujjat' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Qaytarib olish' }))
    await waitFor(() => expect(calls.some((c) => c.init?.method === 'POST')).toBe(true))
    expect(JSON.parse(String(calls.find((c) => c.init?.method === 'POST')?.init?.body))).toEqual({ reason: 'Noto‘g‘ri hujjat' })
  })

  it('keeps a closed case read-only', async () => {
    stubApi({ ...BASE, 'GET /api/v1/cases/case-1': { body: { ...CASE, status: 'closed_no_action' } } })
    renderPage()
    expect(await screen.findByText('Tekshiruv yopilgan')).toBeTruthy()
    const queue = await screen.findByRole('list', { name: 'Dalil so‘rovlari' }, WAIT)
    expect(within(queue).queryAllByRole('button', { name: 'So‘ralgan' })).toHaveLength(0)
    expect(screen.queryByRole('button', { name: 'Qayta hisoblash' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Dalil biriktirish' })).toBeNull()
  })

  it('offers the case’s signal as an event when the case has none', async () => {
    const calls = stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1/market-events': { body: page([]) },
      'POST /api/v1/cases/case-1/market-events': { body: EVENT },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Hodisa sifatida olish' }))
    await waitFor(() => expect(calls.some((c) => c.init?.method === 'POST')).toBe(true))
    expect(JSON.parse(String(calls.find((c) => c.init?.method === 'POST')?.init?.body))).toEqual({ origin: 'signal', signal_id: 'sig-1' })
  })

  it('offers a scope-only case’s own interval as an event, saying when it is the market median series', async () => {
    const calls = stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1': { body: { ...CASE, signals: [], dataset_id: 'test_dataset', product_key: 'test~product', period_start: '2026-11-03', period_end: '2026-11-04' } },
      'GET /api/v1/cases/case-1/market-events': { body: page([]) },
      'POST /api/v1/cases/case-1/market-events': { body: EVENT },
    })
    renderPage()
    expect(await screen.findByText(/bozorning median narx qatori bo‘yicha tuziladi/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Oraliqni hodisa sifatida olish' }))
    await waitFor(() => expect(calls.some((c) => c.init?.method === 'POST')).toBe(true))
    expect(JSON.parse(String(calls.find((c) => c.init?.method === 'POST')?.init?.body))).toMatchObject({
      origin: 'analyst_interval',
      dataset_id: 'test_dataset',
      observation_start: '2026-11-03',
      observation_end: '2026-11-04',
      entity_ids: [],
    })
  })

  it('asks which price type to use when the interval’s series holds several, then posts the chosen one', async () => {
    const calls = stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1': { body: { ...CASE, signals: [], dataset_id: 'test_dataset', product_key: 'test~product', period_start: '2026-11-03', period_end: '2026-11-04' } },
      'GET /api/v1/cases/case-1/market-events': { body: page([]) },
      'POST /api/v1/cases/case-1/market-events': (_url, init) =>
        JSON.parse(String(init?.body)).price_type
          ? { body: EVENT }
          : {
              status: 422,
              body: { title: 'Unprocessable', status: 422, detail: 'Qatorda bir nechta narx turi bor', code: 'price_type_required', request_id: 'c62ebcc5aa', price_types: 'executed, initial_offered' },
            },
    })
    // Hold the chosen type's request, to see the page while it is in flight.
    const answer = globalThis.fetch
    let release = () => {}
    const held = new Promise<void>((r) => (release = r))
    vi.stubGlobal('fetch', async (input: string, init?: RequestInit) => {
      if (init?.method === 'POST' && JSON.parse(String(init.body)).price_type) await held
      return answer(input, init)
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Oraliqni hodisa sifatida olish' }))
    const group = await screen.findByRole('group', { name: 'Hodisa uchun narx turi' })
    // A choice, not a failure: no error notice, and the bare interval button gives way to the types.
    expect(screen.queryByText('Hodisa tuzilmadi')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Oraliqni hodisa sifatida olish' })).toBeNull()
    const offered = within(group).getByRole<HTMLButtonElement>('button', { name: 'boshlang‘ich (taklif) narx' })
    // The pressed button is gone, so focus lands on the first type rather than the page.
    await waitFor(() => expect(document.activeElement).toBe(within(group).getByRole('button', { name: 'bitim narxi' })))
    fireEvent.click(within(group).getByRole('button', { name: 'bitim narxi' }))
    // One event per interval: the other type cannot be sent while the first is in flight.
    await waitFor(() => expect(offered.disabled).toBe(true))
    release()
    const posts = () => calls.filter((c) => c.init?.method === 'POST')
    await waitFor(() => expect(posts()).toHaveLength(2))
    expect(JSON.parse(String(posts()[1].init?.body))).toMatchObject({ origin: 'analyst_interval', product_key: 'test~product', price_type: 'executed' })
    await waitFor(() => expect(offered.disabled).toBe(false))
  })

  it('keeps the price-type choice when the chosen type is refused for another reason, and shows that refusal', async () => {
    stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1': { body: { ...CASE, signals: [], dataset_id: 'test_dataset', product_key: 'test~product', period_start: '2026-11-03', period_end: '2026-11-04' } },
      'GET /api/v1/cases/case-1/market-events': { body: page([]) },
      'POST /api/v1/cases/case-1/market-events': (_url, init) =>
        JSON.parse(String(init?.body)).price_type
          ? { status: 409, body: { title: 'Conflict', status: 409, detail: 'Bu oraliq uchun hodisa allaqachon bor.', code: 'event_exists' } }
          : { status: 422, body: { title: 'Unprocessable', status: 422, detail: 'Qatorda bir nechta narx turi bor', code: 'price_type_required', price_types: 'executed, initial_offered' } },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Oraliqni hodisa sifatida olish' }))
    const group = await screen.findByRole('group', { name: 'Hodisa uchun narx turi' })
    fireEvent.click(within(group).getByRole('button', { name: 'bitim narxi' }))
    expect(await screen.findByText(/Bu oraliq uchun hodisa allaqachon bor/)).toBeTruthy()
    expect(screen.getByRole('group', { name: 'Hodisa uchun narx turi' })).toBeTruthy()
  })

  it('still shows any other refusal of the interval as an error', async () => {
    stubApi({
      ...BASE,
      'GET /api/v1/cases/case-1': { body: { ...CASE, signals: [], dataset_id: 'test_dataset', product_key: 'test~product', period_start: '2026-11-03', period_end: '2026-11-04' } },
      'GET /api/v1/cases/case-1/market-events': { body: page([]) },
      'POST /api/v1/cases/case-1/market-events': { status: 422, body: { title: 'Unprocessable', status: 422, detail: 'Mahsulot kaliti kuzatilmagan.', code: 'unknown_product_key' } },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Oraliqni hodisa sifatida olish' }))
    expect(await screen.findByText(/Mahsulot kaliti kuzatilmagan/)).toBeTruthy()
    expect(screen.queryByRole('group', { name: 'Hodisa uchun narx turi' })).toBeNull()
  })

  it('offers the first evaluation when the event was never evaluated', async () => {
    stubApi({ ...BASE, 'GET /api/v1/cases/case-1/hypotheses': { body: { ...MATRIX, run: null, rows: [] } } })
    renderPage()
    expect(await screen.findByRole('button', { name: 'Gipotezalarni baholash' })).toBeTruthy()
  })

  it('shows an interim state, not a raw error, while the hypotheses API is not deployed', async () => {
    stubApi({ ...BASE, 'GET /api/v1/cases/case-1/market-events': ROUTE_MISSING })
    renderPage()
    expect(await screen.findByText('Gipotezalar: xizmat hali ulanmagan', undefined, WAIT)).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByText(/Not Found/)).toBeNull()
    expect(screen.queryByText(/yuklanmadi/)).toBeNull()
    expect(screen.getByRole('link', { name: 'Tekshiruv sahifasiga qaytish' }).getAttribute('href')).toBe('/tekshiruvlar/case-1')
  })

  it('retries the event list from the interim state, and still shows a server failure as an error', async () => {
    let answer: Answer = ROUTE_MISSING
    stubApi({ ...BASE, 'GET /api/v1/cases/case-1/market-events': () => answer })
    renderPage()
    await screen.findByText('Gipotezalar: xizmat hali ulanmagan', undefined, WAIT)
    answer = { status: 500, body: { title: 'Internal error', status: 500, detail: 'Ichki xato.', code: 'internal_error', request_id: 'feedbeef0000' } }
    fireEvent.click(screen.getByRole('button', { name: 'Qayta urinish' }))
    const alert = await screen.findByRole('alert', undefined, WAIT)
    expect(alert.textContent).toContain('Bozor hodisalari yuklanmadi')
    expect(alert.textContent).toContain('(so‘rov: feedbeef)')
  })

  it('says an action’s endpoint is not connected yet instead of a raw error, saving nothing', async () => {
    stubApi({ ...BASE, 'GET /api/v1/cases/case-1/market-events': { body: page([]) }, 'POST /api/v1/cases/case-1/market-events': ROUTE_MISSING })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Hodisa sifatida olish' }, WAIT))
    const note = await screen.findByText('Hodisa tuzilmadi: xizmat hali ulanmagan', undefined, WAIT)
    expect(note.closest('[role="status"]')?.textContent).toContain('hech narsa saqlanmadi')
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('keeps the deployed regions working while one endpoint is still missing', async () => {
    stubApi({ ...BASE, 'GET /api/v1/cases/case-1/market-events/ev-1/observed-expected': ROUTE_MISSING })
    renderPage()
    expect(await screen.findByText('Narx qatori: xizmat hali ulanmagan', undefined, WAIT)).toBeTruthy()
    expect(await screen.findByRole('button', { name: /H01 Umumiy ulgurji xarajat shoki: batafsil/ }, WAIT)).toBeTruthy()
    expect(screen.queryByText(/Not Found/)).toBeNull()
  })

  it('still reports a missing record of the module as an error', async () => {
    stubApi({ ...BASE, 'GET /api/v1/cases/case-1/market-events/ev-1/observed-expected': { status: 404, body: { title: 'Not found', status: 404, detail: 'Hodisa topilmadi.', code: 'event_not_found' } } })
    renderPage()
    expect(await screen.findByText('Narx qatori yuklanmadi', undefined, WAIT)).toBeTruthy()
    expect(screen.getByText(/Hodisa topilmadi\./)).toBeTruthy()
  })

  it('reports an unknown case', async () => {
    stubApi({ ...BASE, 'GET /api/v1/cases/case-1': { status: 404, body: { title: 'Topilmadi', status: 404, detail: 'case', code: 'case_not_found' } } })
    renderPage()
    expect(await screen.findByText('Tekshiruv topilmadi')).toBeTruthy()
  })
})

describe('interim states while the API is deployed in steps', () => {
  const problem = (body: Record<string, unknown>) => new ApiProblem(body as never)

  it('tells a missing route from the module’s own not-found', () => {
    expect(isServiceMissing(problem(ROUTE_MISSING.body as Record<string, unknown>))).toBe(true)
    // A 405 means a wrong method on a deployed path: a client bug, shown as an error.
    expect(isServiceMissing(problem({ title: 'Method Not Allowed', status: 405, detail: 'Method Not Allowed', code: 'method_not_allowed' }))).toBe(false)
    expect(isServiceMissing(problem({ title: 'Not found', status: 404, detail: 'Hodisa topilmadi.', code: 'event_not_found' }))).toBe(false)
    expect(isServiceMissing(problem({ title: 'Not found', status: 404, detail: 'Not found', code: 'not_found' }))).toBe(false)
    expect(isServiceMissing(new TypeError('Failed to fetch'))).toBe(false)
  })

  it('shows a failed action as interim when its endpoint is missing, otherwise the problem with its request id', () => {
    const { unmount } = render(<ProblemNotice title="Stsenariy tayyorlanmadi" error={problem({ ...(ROUTE_MISSING.body as Record<string, unknown>), request_id: '0123456789ab' })} />)
    const note = screen.getByRole('status').textContent ?? ''
    expect(note).toContain('Stsenariy tayyorlanmadi: xizmat hali ulanmagan')
    expect(note).toContain('hech narsa saqlanmadi')
    expect(note).toContain('(so‘rov: 01234567)')
    expect(screen.queryByText(/Not Found/)).toBeNull()
    unmount()
    const { unmount: unmount2 } = render(
      <ProblemNotice title="Taqqoslanmadi" error={problem({ title: 'x', status: 409, detail: 'Simulyatsiya hali tugamagan.', code: 'run_not_ready', request_id: 'abcdef123456' })} infoCodes={['run_not_ready']} />,
    )
    expect(screen.getByRole('status').textContent).toContain('Simulyatsiya hali tugamagan. (so‘rov: abcdef12)')
    unmount2()
    render(<ProblemNotice title="Saqlanmadi" error={problem({ title: 'x', status: 500, detail: 'Ichki xato.', code: 'internal_error' })} />)
    expect(screen.getByRole('alert').textContent).toContain('Ichki xato.')
  })
})

describe('HypothesisSummary for the case page', () => {
  function renderSummary() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    return render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <HypothesisSummary caseId="case-1" />
        </MemoryRouter>
      </QueryClientProvider>,
    )
  }

  it('shows the states of the latest run and the open evidence requests, with a link into the workspace', async () => {
    stubApi(BASE)
    renderSummary()
    const states = await screen.findByRole('list', { name: 'Gipotezalar holati' }, WAIT)
    expect(within(states).getAllByRole('listitem').length).toBeGreaterThan(0)
    expect(states.textContent).toContain('H01')
    expect(await screen.findByText(/Ochiq dalil so‘rovlari: /, undefined, WAIT)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Gipotezalar ish maydonini ochish' }).getAttribute('href')).toBe('/tekshiruvlar/case-1/gipotezalar')
  })

  it('draws nothing while the case has no market event', async () => {
    const calls = stubApi({ ...BASE, 'GET /api/v1/cases/case-1/market-events': { body: page([]) } })
    const { container } = renderSummary()
    await waitFor(() => expect(calls.some((c) => c.url.pathname.endsWith('/market-events'))).toBe(true))
    expect(container.textContent).toBe('')
  })
})
