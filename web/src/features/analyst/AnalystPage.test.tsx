// @vitest-environment jsdom
/**
 * The AI analyst page over a recorded SSE stream (fixtures/real_stack.sse, captured from the real API with the
 * recorded provider) and the stored result it cites. fetch is stubbed; the stream body is replayed in small chunks.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import type { RunEvent, StoredResult } from '../../api/generated/contracts'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import AnalystPage from './AnalystPage'
import { analystKeys } from './api'
import { Canvas } from './Canvas'
import { BlockActionsProvider, BlockView } from './blocks'
import recorded from './fixtures/real_stack.sse?raw'
import results from './fixtures/real_stack.results.json'
import { clearLiveRun } from './liveRun'
import type { Block } from './model'

vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

const RESULTS = results as unknown as Record<string, StoredResult>
const [SERIES_ID] = Object.keys(RESULTS)
const EVENTS: RunEvent[] = recorded
  .split('\n')
  .filter((l) => l.startsWith('data: '))
  .map((l) => JSON.parse(l.slice(6)) as RunEvent)
const RUN_ID = EVENTS[0].run_id
const BLOCKS = EVENTS.filter((e) => e.type === 'block').map((e) => (e as Extract<RunEvent, { type?: 'block' }>).block)
const SESSION_ID = '01a23621-fda8-77c3-a89a-b919ce08137a'
const NUM = (digits: string) => new RegExp(digits.split(' ').join('[\\s\\u00a0\\u202f]'))
// The recorded series: the key metric's last and first quotes come from it, never from constants in the test.
const SERIES = RESULTS[SERIES_ID]
const VALUE_AT = SERIES.columns.findIndex((c) => c.name === 'value')
const VALUES = SERIES.rows.map((r) => r[VALUE_AT]).filter((v) => v !== null).map(Number)
const GROUPED = (n: number) => Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ' ')

beforeAll(() => installLayoutStubs())
afterEach(() => {
  vi.unstubAllGlobals()
  clearLiveRun()
})

function sseBody(text: string, hold?: Promise<string>): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    async start(controller) {
      for (let i = 0; i < text.length; i += 512) {
        controller.enqueue(encoder.encode(text.slice(i, i + 512)))
        await Promise.resolve()
      }
      if (hold) controller.enqueue(encoder.encode(await hold))
      controller.close()
    },
  })
}

interface Call {
  method: string
  path: string
  query: string
  body: unknown
}

/** A selection as GET /analyst/context resolves it (the shape of contracts/analyst.py ResolvedContext). */
const RESOLVED = {
  context: { kind: 'price_movement', dataset_id: 'uzex_weekly_quotes', product_key: 'sugar~ee79ebe7', region: '1726', date_to: '2026-11-23' },
  title_uz: 'Narx harakati · Shakar (TS-2)',
  items: [
    { key: 'dataset_id', label_uz: 'Manba', value: 'uzex.uz haftalik kotirovkalari' },
    { key: 'product_key', label_uz: 'Mahsulot', value: 'Shakar (TS-2)' },
    { key: 'region', label_uz: 'Hudud', value: 'Toshkent shahri' },
  ],
  data_class: 'synthetic_evaluation',
  data_class_label_uz: 'Sintetik baholash',
  demo: true,
  questions: ['Bu narx harakatini nima tushuntiradi?', 'Harakat boshqa hududlarda ham bormi?'],
  tool_args: { dataset_id: 'uzex_weekly_quotes', product_key: 'sugar~ee79ebe7', region_id: 'toshkent_shahri' },
}

const PERSISTED = (question: string, n: number) => [
  { id: `q${n}`, seq: 2 * n - 1, role: 'user', text: question, blocks: [], mode: 'standard', created_at: '2026-12-02T09:42:00Z' },
  { id: `a${n}`, seq: 2 * n, role: 'assistant', text: null, blocks: BLOCKS, run_id: RUN_ID, mode: 'standard', created_at: '2026-12-02T09:42:00Z' },
]

function stubApi(
  options: {
    configured?: boolean
    /** The caller's role lacks ai.use: the analyst API answers 403 everywhere. */
    forbidden?: boolean
    stream?: () => ReadableStream<Uint8Array>
    onCancel?: () => void
    turns?: unknown[]
    /** The server refuses the question with this status before any run starts. */
    refuse?: number
    /** Stored results are answered only once this settles. */
    resultsGate?: Promise<void>
    /** GET /context answers this resolved selection, or refuses it with this status. */
    context?: object | number
  } = {},
) {
  const calls: Call[] = []
  let asked = false
  const json = (body: unknown, status = 200) =>
    new Response(status === 204 ? null : JSON.stringify(body), {
      status,
      headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
    })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const url = new URL(input, 'http://localhost')
      const method = (init?.method ?? 'GET').toUpperCase()
      const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
      const p = url.pathname.replace('/api/v1/analyst', '')
      calls.push({ method, path: p, query: url.search, body })
      if (options.forbidden && url.pathname.startsWith('/api/v1/analyst')) {
        return json({ title: 'Ruxsat yo‘q', status: 403, detail: 'Bu amal uchun ruxsatingiz yo‘q.', code: 'forbidden' }, 403)
      }
      if (url.pathname === '/api/v1/observations/datasets') {
        return json([{ dataset_id: 'uzex_weekly_quotes', label: 'uzex.uz haftalik kotirovkalari', product_keys: [{ product_key: 'sugar~3d8a3875', label: 'Shakar (TS-2)' }] }])
      }
      if (p === '/status') {
        const configured = options.configured ?? true
        return json({ configured, provider: 'anthropic', models: {}, models_verified: configured, missing: configured ? [] : ['ANTHROPIC_API_KEY'], daily_token_budget: 3_000_000, used_tokens_today: 0 })
      }
      if (p === '/suggestions') {
        return json([
          { label: 'Bozor narxlari dinamikasini tahlil qilish', question: 'Shakar narxi qanday o‘zgardi?', state: {}, requires: [] },
          { label: 'Chakana o‘rtacha narxlar dinamikasi', question: 'Un narxi qanday o‘zgardi?', state: {}, requires: [], demo: true },
          { label: 'Tranzaksiya ishonchliligi', question: 'Fiskal cheklar?', state: {}, requires: ['Soliq fiskal cheklari: awaiting_authorization'] },
        ])
      }
      if (p === '/context') {
        const answer = options.context
        if (typeof answer === 'number') return json({ title: 'Topilmadi', status: answer, detail: 'Mahsulot kaliti sugar~00000000 kuzatuvlarda yo‘q.', code: 'context_not_found' }, answer)
        return answer ? json(answer) : json({ title: 'Topilmadi', status: 404, detail: p, code: 'not_found' }, 404)
      }
      if (p === '/sessions' && method === 'GET') return json({ items: [], total: 0, limit: 50, offset: 0 })
      if (p === '/sessions' && method === 'POST') {
        return json({ id: SESSION_ID, title: 'Yangi tahlil', state: {}, created_at: '2026-12-02T09:42:00Z', updated_at: '2026-12-02T09:42:00Z' }, 201)
      }
      if (p === `/sessions/${SESSION_ID}` && method === 'GET') {
        return json({
          id: SESSION_ID,
          title: 'uzex.uz bo‘yicha shakar narxi',
          state: { dataset_id: 'uzex_weekly_quotes', product_keys: ['sugar~3d8a3875'] },
          created_at: '2026-12-02T09:42:00Z',
          updated_at: '2026-12-02T09:42:08Z',
          turns: options.turns
            ? options.turns
            : asked
            ? [
                { id: 't1', seq: 1, role: 'user', text: 'Shakar narxi qanday o‘zgardi?', blocks: [], mode: 'standard', created_at: '2026-12-02T09:42:00Z' },
                { id: 't2', seq: 2, role: 'assistant', text: null, blocks: BLOCKS, run_id: RUN_ID, mode: 'standard', created_at: '2026-12-02T09:42:00Z' },
              ]
            : [],
        })
      }
      if (p === `/sessions/${SESSION_ID}/turns` && method === 'POST') {
        if (options.refuse) return json({ title: 'Rad etildi', status: options.refuse, detail: 'Kunlik limit tugadi.', code: 'budget_exhausted' }, options.refuse)
        asked = true
        return new Response((options.stream ?? (() => sseBody(recorded)))(), { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
      }
      if (p === `/runs/${RUN_ID}/cancel`) {
        options.onCancel?.()
        return json({ id: RUN_ID, status: 'cancelled' })
      }
      if (p.startsWith('/results/')) {
        await options.resultsGate
        const found = RESULTS[decodeURIComponent(p.slice('/results/'.length))]
        return found ? json(found) : json({ title: 'Topilmadi', status: 404, detail: 'Natija topilmadi.', code: 'result_not_found' }, 404)
      }
      return json({ title: 'Topilmadi', status: 404, detail: p, code: 'not_found' }, 404)
    }),
  )
  return calls
}

function renderPage(route = '/ai-analyst') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/ai-analyst" element={<AnalystPage />} />
          <Route path="/ai-analyst/:sessionId" element={<AnalystPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

/** Press Yuborish once the status query has enabled it. */
async function send(user: ReturnType<typeof userEvent.setup>) {
  const button = screen.getByRole('button', { name: 'Yuborish' })
  await waitFor(() => expect(button.hasAttribute('disabled')).toBe(false))
  await user.click(button)
}

describe('AnalystPage', () => {
  it('streams a question into tool rows, validated blocks and the evidence panel', async () => {
    const calls = stubApi()
    const user = userEvent.setup()
    renderPage()
    expect(await screen.findByRole('navigation', { name: 'Tahlil sessiyalari' })).toBeTruthy() // open on the start screen
    expect(screen.getByRole('region', { name: 'Tahlil maydoni' })).toBeTruthy() // never a second <main> in the shell's
    expect(document.querySelectorAll('main')).toHaveLength(0) // the page renders none; the shell renders the one

    expect(await screen.findByText('Shakar narxi qanday o‘zgardi?')).toBeTruthy()
    expect(screen.getByText(/Hozircha mumkin emas: Soliq fiskal cheklari/)).toBeTruthy()

    await user.type(screen.getByRole('textbox', { name: 'Savol' }), 'uzex.uz haftalik kotirovkasida shakar narxi qanday o‘zgardi?')
    await send(user)

    expect(await screen.findByText(/haftalik birja kotirovkalarida shakar \(TS-2\) narxi ko‘rsatildi/)).toBeTruthy()
    const turn = calls.find((c) => c.method === 'POST' && c.path.endsWith('/turns'))
    expect(turn?.path).toBe(`/sessions/${SESSION_ID}/turns`)
    expect(turn?.body).toMatchObject({ text: 'uzex.uz haftalik kotirovkasida shakar narxi qanday o‘zgardi?', mode: 'standard' })

    const tools = screen.getByRole('list', { name: 'Tahlil vositalari' })
    await waitFor(() => expect(within(tools).getAllByText(/^Bajarildi/)).toHaveLength(2))
    expect(within(tools).getByText('get_observed_price_series')).toBeTruthy()
    // §18: the timeline names each step's phase and the datasets its results come from; its heading sums the steps
    expect(within(tools).getAllByText('Ma’lumot olinmoqda').length).toBeGreaterThan(0)
    await waitFor(() => expect(within(tools).getAllByText(/^Manba: /).length).toBeGreaterThan(0))
    expect(screen.getByRole('button', { name: /^Bajarilgan amallar: 2 ta amal/ })).toBeTruthy()

    // The key metric shows the values the server resolved from the stored result (last and first week).
    const metric = screen.getByRole('region', { name: 'Oxirgi haftadagi kotirovka' })
    await waitFor(() => expect(within(metric).getByText(NUM(GROUPED(VALUES[VALUES.length - 1])))).toBeTruthy())
    expect(within(metric).getByText(NUM(GROUPED(VALUES[0])))).toBeTruthy()
    expect(within(metric).getByText('Kuzatilgan · ochiq manba')).toBeTruthy()

    expect(await screen.findByRole('img', { name: /Shakar \(TS-2\): haftalik birja kotirovkasi/ })).toBeTruthy()
    expect(screen.getByText('Hisoblangan natija')).toBeTruthy()
    expect(screen.getByText(/bitta sotuvchini qamraydi/)).toBeTruthy()

    const evidence = screen.getByRole('complementary', { name: 'Dalillar va manbalar' })
    await waitFor(() => expect(within(evidence).getByText(SERIES_ID)).toBeTruthy())
    expect(within(evidence).getAllByText('Kuzatilgan · ochiq manba').length).toBeGreaterThan(0)
    expect(within(evidence).getAllByText('uzex_weekly_quotes').length).toBeGreaterThan(0)
    // the stored result's own title (migration 0005), recorded from the real stack
    expect(within(evidence).getByText(/Birja kotirovkasi \(joriy narx\)/)).toBeTruthy()
    for (const format of ['JSON', 'CSV', 'HTML']) expect(within(evidence).getByRole('button', { name: format })).toBeTruthy()

    await waitFor(() => expect(screen.getByRole('button', { name: 'Boshqa tovar' }).hasAttribute('disabled')).toBe(false))
    expect(screen.getByText(/2 vosita chaqiruvi/)).toBeTruthy()
    // the scope names the catalogue's dataset and product, never their keys
    const scope = screen.getByText(/Doira \(keyingi savollar uchun\)/).closest('p') as HTMLElement
    await waitFor(() => expect(within(scope).getByText('uzex.uz haftalik kotirovkalari')).toBeTruthy())
    expect(within(scope).getByText('Shakar (TS-2)')).toBeTruthy()
    expect(within(scope).queryByText(/sugar~|uzex_weekly_quotes/)).toBeNull()
  })

  it('stops a running analysis through the cancel endpoint', async () => {
    const started = recorded.split('\n\n')[0] + '\n\n'
    let release: (text: string) => void = () => {}
    const hold = new Promise<string>((resolve) => (release = resolve))
    const calls = stubApi({
      turns: PERSISTED('Uzoq tahlil', 1), // the server's copy of this very run (same run id)
      stream: () => sseBody(started, hold),
      onCancel: () => release(`event: run.cancelled\ndata: ${JSON.stringify({ type: 'run.cancelled', run_id: RUN_ID, reason: 'user', finished_at: '2026-12-02T09:42:03Z' })}\n\n`),
    })
    const user = userEvent.setup()
    renderPage()
    const box = await screen.findByRole('textbox', { name: 'Savol' })
    await waitFor(() => expect(box.hasAttribute('disabled')).toBe(false))
    await user.type(box, 'Uzoq tahlil')
    await send(user)
    await user.click(await screen.findByRole('button', { name: 'To‘xtatish' }))
    expect(await screen.findAllByText(/Tahlil to‘xtatildi/)).toHaveLength(2) // the notice and the live announcement
    expect(screen.queryByRole('button', { name: 'To‘xtatish' })).toBeNull()
    expect(calls.some((c) => c.method === 'POST' && c.path === `/runs/${RUN_ID}/cancel`)).toBe(true)
    // the streamed run replaces its persisted copy: the question is listed once, so there is nothing to move between
    expect(screen.queryByRole('navigation', { name: 'Sessiyadagi savollar' })).toBeNull()
    expect(screen.getAllByRole('heading', { level: 2, name: 'Uzoq tahlil' })).toHaveLength(1)
  })

  it('keeps an earlier answer listed when a question is refused before its run starts', async () => {
    const legacy = PERSISTED('Oldingi savol', 1).map((t) => (t.role === 'assistant' ? { ...t, run_id: null } : t))
    stubApi({ turns: legacy, refuse: 429 })
    const user = userEvent.setup()
    renderPage(`/ai-analyst/${SESSION_ID}`)
    expect(await screen.findByRole('heading', { level: 2, name: 'Oldingi savol' })).toBeTruthy()
    await user.type(screen.getByRole('textbox', { name: 'Savol' }), 'Yangi savol')
    await send(user)
    expect(await screen.findByText(/Kunlik limit tugadi/)).toBeTruthy()
    // the refused question has no run id, so no persisted answer is taken for its copy
    const nav = screen.getByRole('navigation', { name: 'Sessiyadagi savollar' })
    expect(within(nav).getByRole('button', { name: /Oldingi savol/ })).toBeTruthy()
    expect(within(nav).getByRole('button', { name: /Yangi savol/ })).toBeTruthy()
  })

  it('asks about a view’s selection: the resolved chip, its questions, and the context with each question', async () => {
    const calls = stubApi({ context: RESOLVED })
    const user = userEvent.setup()
    renderPage('/ai-analyst?ask=price_movement&product_key=sugar~ee79ebe7&region=1726&range=2W&chart=line')
    const chip = await screen.findByRole('region', { name: 'Savol konteksti' })
    expect(within(chip).getByText(RESOLVED.title_uz)).toBeTruthy()
    expect(within(chip).getByText('Sintetik baholash')).toBeTruthy()
    expect(within(chip).getByText('Namuna maʼlumot')).toBeTruthy() // decision 53: the demo badge rides with the selection
    expect(within(chip).getByText('Toshkent shahri')).toBeTruthy()
    expect(screen.queryByText('Bozor narxlari dinamikasini tahlil qilish')).toBeNull() // the general suggestions give way
    // only the analyst's keys are sent, and a value that does not parse (2W) is dropped, never replaced
    const lookup = calls.find((c) => c.path === '/context')
    expect(new URLSearchParams(lookup?.query ?? '')).toEqual(new URLSearchParams('kind=price_movement&product_key=sugar~ee79ebe7&region=1726'))

    const question = within(chip).getByRole('button', { name: RESOLVED.questions[0] })
    await waitFor(() => expect(question.hasAttribute('disabled')).toBe(false))
    await user.click(question)
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path.endsWith('/turns'))).toBe(true))
    const turn = calls.find((c) => c.method === 'POST' && c.path.endsWith('/turns'))
    expect(turn?.body).toMatchObject({ text: RESOLVED.questions[0], context: { kind: 'price_movement', product_key: 'sugar~ee79ebe7', region: '1726' } })
    expect(turn?.body).not.toHaveProperty('context.range')
    // the selection stays with the new session's URL, so a follow-up question keeps it
    expect(await screen.findByRole('region', { name: 'Savol konteksti' })).toBeTruthy()
  })

  it('says when a selection does not resolve, and dismissing it brings back the general questions', async () => {
    stubApi({ context: 404 })
    const user = userEvent.setup()
    renderPage('/ai-analyst?ask=product&product_key=sugar~00000000')
    expect(await screen.findByText('Tanlov tekshiruvdan o‘tmadi')).toBeTruthy()
    expect(screen.getByText(/sugar~00000000 kuzatuvlarda yo‘q/)).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Tanlovni olib tashlash' }))
    expect(await screen.findByText('Bozor narxlari dinamikasini tahlil qilish')).toBeTruthy()
    // decision 53: only the suggestion asked of a demo dataset carries the badge
    const general = screen.getByRole('list', { name: 'Mavjud ma’lumotga mos savollar' })
    const [real, demo] = within(general).getAllByRole('listitem')
    expect(within(real).queryByText('Namuna maʼlumot')).toBeNull()
    expect(within(demo).getByText('Namuna maʼlumot')).toBeTruthy()
    expect(screen.queryByText('Tanlov tekshiruvdan o‘tmadi')).toBeNull()
  })

  it('explains a missing API key and disables the composer', async () => {
    stubApi({ configured: false })
    renderPage()
    expect(await screen.findByText('AI tahlilchi sozlanmagan')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Yuborish' }).hasAttribute('disabled')).toBe(true)
    for (const button of screen.getAllByRole('button', { name: 'Shu savolni berish' })) expect(button.hasAttribute('disabled')).toBe(true)
  })

  it('shows one clear state to a role without the analyst permission, with no composer or retry', async () => {
    stubApi({ forbidden: true })
    renderPage(`/ai-analyst/${SESSION_ID}`) // opened by its URL; the menu hides the page from this role
    expect(await screen.findByText('AI tahlilchidan foydalanishga ruxsatingiz yo‘q')).toBeTruthy()
    expect(screen.queryByRole('textbox', { name: 'Savol' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Yuborish' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Qayta urinish' })).toBeNull()
    expect(screen.queryByText('Yangi tahlil')).toBeNull()
    expect(screen.queryByText('Bozor bo‘yicha savol bering')).toBeNull()
  })
})

describe('block registry', () => {
  it('shows a key metric’s quality notes beside it and marks demo results with the badge (§20, decision 53)', async () => {
    stubApi()
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const demo = { ...RESULTS[SERIES_ID], result_id: 'demo-1', provenance: 'synthetic_evaluation', demo: true } as StoredResult
    client.setQueryData(analystKeys.result('demo-1'), demo)
    render(
      <QueryClientProvider client={client}>
        <BlockActionsProvider value={{ ask: () => {}, canAsk: true }}>
          <BlockView block={{ type: 'key_metric', label: 'Namunadagi kuzatuvlar', ref: { result_id: 'demo-1', path: 'facts.observations' }, value: 508, format: 'integer', unit: 'kuzatuv', quality_notes: ['Kunlar orasida bo‘shliqlar bor.'] }} />
          <BlockView block={{ type: 'key_metric', label: 'Kuzatuvlar soni', ref: { result_id: SERIES_ID, path: 'facts.observations' }, value: 508, format: 'integer' }} />
          <BlockView block={{ type: 'key_metric', label: 'Oxirgi narx', ref: { result_id: SERIES_ID, path: 'facts.observations' }, value: 11_920_000, comparison: { result_id: SERIES_ID, path: 'facts.observations' }, comparison_value: 11_895_000, format: 'integer' }} />
        </BlockActionsProvider>
      </QueryClientProvider>,
    )
    const flagged = screen.getByRole('region', { name: 'Namunadagi kuzatuvlar' })
    expect(within(within(flagged).getByRole('list', { name: 'Ma’lumot sifati' })).getByText('Kunlar orasida bo‘shliqlar bor.')).toBeTruthy()
    expect(within(flagged).getByText('Namuna maʼlumot')).toBeTruthy()
    expect(within(flagged).getByText('Sintetik baholash')).toBeTruthy()
    // market colours: a comparison gives the value its direction, as an arrow with its label
    const rising = screen.getByRole('region', { name: 'Oxirgi narx' })
    expect(within(rising).getByRole('img', { name: 'o‘sdi' })).toBeTruthy()
    const real = screen.getByRole('region', { name: 'Kuzatuvlar soni' })
    await waitFor(() => expect(within(real).getByText('Kuzatilgan · ochiq manba')).toBeTruthy())
    expect(within(real).queryByText('Namuna maʼlumot')).toBeNull()
    expect(within(real).queryByRole('list', { name: 'Ma’lumot sifati' })).toBeNull()
  })

  it('lists each result an evidence block cites once, with the cited paths only in its tooltip', () => {
    stubApi()
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <BlockView
          block={{
            type: 'evidence',
            refs: [{ result_id: SERIES_ID, path: 'column.value.min' }, { result_id: SERIES_ID, path: 'column.value.max' }, { result_id: 'other-result' }],
            sources: [],
          }}
        />
      </QueryClientProvider>,
    )
    const ids = screen.getByRole('list', { name: 'Natija identifikatorlari' })
    const items = within(ids).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(within(ids).queryByText(/column\.value/)).toBeNull()
    expect(within(items[0]).getByText(SERIES_ID.slice(0, 8)).getAttribute('title')).toBe('column.value.min, column.value.max')
    expect(within(items[1]).getByText('other-re').getAttribute('title')).toBeNull()
  })

  it('renders each of the 12 block types', () => {
    stubApi()
    const ref = { result_id: SERIES_ID }
    const all: Block[] = [
      { type: 'summary', text: 'Xulosa matni', refs: [ref] },
      { type: 'narrative', text: 'Bayon matni', refs: [ref] },
      { type: 'key_metric', label: 'Ko‘rsatkich', ref: { ...ref, path: 'facts.observations' }, value: 508, format: 'integer' },
      { type: 'finding', title: 'Topilma', text: 'Topilma matni', epistemic_status: 'observed_fact', refs: [ref] },
      { type: 'chart', chart: { chart_type: 'line', title: 'Grafik', query_result_id: SERIES_ID, x_axis: { column: 'period', scale: 'time' }, y_axes: [{ column: 'value_max' }], series: [{ y_column: 'value_max' }] } },
      { type: 'data_table', title: 'Jadval', result_id: SERIES_ID, columns: ['period', 'value_max'] },
      { type: 'evidence', refs: [ref], sources: [] },
      { type: 'methodology', text: 'Usul matni', method_ids: ['envelope_then_median'] },
      { type: 'limitation', text: 'Cheklov matni', severity: 'blocking' },
      { type: 'economic_context', factors: [{ factor: 'Valyuta kursi', status: 'unavailable', text: 'Kurs ma’lumoti yo‘q' }] },
      { type: 'alternative_explanation', factor: 'Mavsumiylik', status: 'unresolved', text: 'Tekshirilmagan' },
      { type: 'follow_up', actions: [{ label: 'Keyingi', question: 'Keyingi savol?' }] },
    ]
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const { container } = render(
      <QueryClientProvider client={client}>
        <BlockActionsProvider value={{ ask: () => {}, canAsk: true }}>
          {all.map((b) => (
            <BlockView key={b.type} block={b} />
          ))}
          <BlockView block={{ type: 'unknown' } as unknown as Block} />
        </BlockActionsProvider>
      </QueryClientProvider>,
    )
    const rendered = [...container.querySelectorAll('[data-block]')].map((el) => el.getAttribute('data-block'))
    expect(rendered).toEqual(all.map((b) => b.type))
    expect(screen.getByText('Tahlil uchun shart bajarilmagan')).toBeTruthy()
    expect(screen.getByText('Kuzatilgan fakt')).toBeTruthy()
    expect(screen.getByText('Ma’lumot yo‘q')).toBeTruthy()
  })
})

describe('research canvas', () => {
  it('lays out the answer by intent and opens a block in the inspector', async () => {
    stubApi({ turns: PERSISTED('Shakar narxi qanday o‘zgardi?', 1) })
    const user = userEvent.setup()
    renderPage(`/ai-analyst/${SESSION_ID}`)

    expect(await screen.findByRole('heading', { level: 2, name: 'Shakar narxi qanday o‘zgardi?' })).toBeTruthy()
    // the chart cites an observations.series result: a price answer with the chart as the dominant panel
    expect(await screen.findByText('Narx harakati')).toBeTruthy()
    const dominant = screen.getByRole('group', { name: 'Asosiy panel' })
    expect(within(dominant).getByRole('img', { name: /Shakar \(TS-2\): haftalik birja kotirovkasi/ })).toBeTruthy()
    expect(within(screen.getByRole('group', { name: 'Asosiy ko‘rsatkichlar' })).getByRole('region', { name: 'Oxirgi haftadagi kotirovka' })).toBeTruthy()
    expect(screen.getByRole('group', { name: 'Cheklovlar' })).toBeTruthy()
    expect(screen.queryByRole('group', { name: 'Qo‘shimcha panellar' })).toBeNull() // empty regions take no space

    const inspector = screen.getByRole('complementary', { name: 'Dalillar va manbalar' })
    expect(within(inspector).getByText('Butun javob')).toBeTruthy()
    const metric = screen.getByRole('region', { name: 'Oxirgi haftadagi kotirovka' })
    await user.click(within(metric).getByRole('button', { name: 'Dalillarini inspektorda ko‘rsatish' }))
    expect(within(inspector).getByText('Ko‘rsatkich: Oxirgi haftadagi kotirovka')).toBeTruthy()
    await waitFor(() => expect(within(inspector).getByText(SERIES_ID)).toBeTruthy())
    expect(within(metric).getByRole('button', { name: 'Inspektorda butun javobni ko‘rsatish' }).getAttribute('aria-pressed')).toBe('true')

    await user.click(within(inspector).getByRole('button', { name: 'Butun javob' }))
    expect(within(inspector).queryByText('Ko‘rsatkich: Oxirgi haftadagi kotirovka')).toBeNull()

    // Mezon: the cited results have loaded with rows, so «Dalilni ochish» is offered and moves focus to the evidence
    await user.click(await screen.findByRole('button', { name: /Dalilni ochish/ }))
    expect(document.activeElement).toBe(inspector)
  })

  it('animates only blocks that arrive while a run streams, never a finished answer (§17)', () => {
    stubApi()
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const blocks: Block[] = [{ type: 'summary', text: 'Xulosa matni' }]
    const { container, rerender } = render(
      <QueryClientProvider client={client}>
        <Canvas blocks={blocks} selected={null} onSelect={() => {}} streaming />
      </QueryClientProvider>,
    )
    expect(container.querySelector('[data-streaming]')).toBeTruthy()
    rerender(
      <QueryClientProvider client={client}>
        <Canvas blocks={blocks} selected={null} onSelect={() => {}} />
      </QueryClientProvider>,
    )
    expect(container.querySelector('[data-streaming]')).toBeNull()
  })

  it('lays out a saved answer once, after its dominant panel’s kind is known', async () => {
    let release: () => void = () => {}
    stubApi({ turns: PERSISTED('Shakar narxi qanday o‘zgardi?', 1), resultsGate: new Promise<void>((resolve) => (release = resolve)) })
    const { container } = renderPage(`/ai-analyst/${SESSION_ID}`)
    expect(await screen.findByRole('heading', { level: 2, name: 'Shakar narxi qanday o‘zgardi?' })).toBeTruthy()
    // no general layout is shown first: the canvas waits, marked busy, while the kind is unknown
    expect(container.querySelector('[aria-busy="true"]')).toBeTruthy()
    expect(container.querySelector('[data-intent]')).toBeNull()
    expect(screen.queryByRole('group', { name: 'Xulosa' })).toBeNull()
    release()
    expect(await screen.findByText('Narx harakati')).toBeTruthy()
    expect(container.querySelector('[data-intent]')?.getAttribute('data-intent')).toBe('price')
    expect(screen.getByRole('group', { name: 'Xulosa' })).toBeTruthy()
    expect(container.querySelector('[aria-busy="true"]')).toBeNull()
  })

  it('moves between the session’s questions and collapses the session rail', async () => {
    stubApi({ turns: [...PERSISTED('Birinchi savol', 1), ...PERSISTED('Ikkinchi savol', 2)] })
    const user = userEvent.setup()
    renderPage(`/ai-analyst/${SESSION_ID}`)

    const nav = await screen.findByRole('navigation', { name: 'Sessiyadagi savollar' })
    expect(screen.getByRole('heading', { level: 2, name: 'Ikkinchi savol' })).toBeTruthy() // the latest by default
    // a block opened in the inspector belongs to its question: moving to another question shows the whole answer
    const inspector = screen.getByRole('complementary', { name: 'Dalillar va manbalar' })
    const metric = await screen.findByRole('region', { name: 'Oxirgi haftadagi kotirovka' })
    await user.click(within(metric).getByRole('button', { name: 'Dalillarini inspektorda ko‘rsatish' }))
    expect(within(inspector).getByText('Ko‘rsatkich: Oxirgi haftadagi kotirovka')).toBeTruthy()
    await user.click(within(nav).getByRole('button', { name: /Birinchi savol/ }))
    expect(screen.getByRole('heading', { level: 2, name: 'Birinchi savol' })).toBeTruthy()
    expect(within(inspector).getByText('Butun javob')).toBeTruthy()
    expect(within(inspector).queryByText('Ko‘rsatkich: Oxirgi haftadagi kotirovka')).toBeNull()
    expect(within(nav).getByRole('button', { name: /Birinchi savol/ }).getAttribute('aria-current')).toBe('true')

    // an open session folds the rail so the canvas gets the width; the toggle opens and folds it
    expect(screen.queryByRole('navigation', { name: 'Tahlil sessiyalari' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Sessiyalar ro‘yxatini ko‘rsatish' }).textContent).toContain('Sessiyalar') // a visible name
    await user.click(screen.getByRole('button', { name: 'Sessiyalar ro‘yxatini ko‘rsatish' }))
    expect(screen.getByRole('navigation', { name: 'Tahlil sessiyalari' })).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Sessiyalar ro‘yxatini yashirish' }))
    expect(screen.queryByRole('navigation', { name: 'Tahlil sessiyalari' })).toBeNull()
  })
})
