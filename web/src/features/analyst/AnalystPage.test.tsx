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
  body: unknown
}

function stubApi(options: { configured?: boolean; stream?: () => ReadableStream<Uint8Array>; onCancel?: () => void } = {}) {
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
      calls.push({ method, path: p, body })
      if (p === '/status') {
        const configured = options.configured ?? true
        return json({ configured, provider: 'anthropic', models: {}, models_verified: configured, missing: configured ? [] : ['ANTHROPIC_API_KEY'], daily_token_budget: 3_000_000, used_tokens_today: 0 })
      }
      if (p === '/suggestions') {
        return json([
          { label: 'Bozor narxlari dinamikasini tahlil qilish', question: 'Shakar narxi qanday o‘zgardi?', state: {}, requires: [] },
          { label: 'Tranzaksiya ishonchliligi', question: 'Fiskal cheklar?', state: {}, requires: ['Soliq fiskal cheklari: awaiting_authorization'] },
        ])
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
          turns: asked
            ? [
                { id: 't1', seq: 1, role: 'user', text: 'Shakar narxi qanday o‘zgardi?', blocks: [], mode: 'standard', created_at: '2026-12-02T09:42:00Z' },
                { id: 't2', seq: 2, role: 'assistant', text: null, blocks: BLOCKS, run_id: RUN_ID, mode: 'standard', created_at: '2026-12-02T09:42:00Z' },
              ]
            : [],
        })
      }
      if (p === `/sessions/${SESSION_ID}/turns` && method === 'POST') {
        asked = true
        return new Response((options.stream ?? (() => sseBody(recorded)))(), { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
      }
      if (p === `/runs/${RUN_ID}/cancel`) {
        options.onCancel?.()
        return json({ id: RUN_ID, status: 'cancelled' })
      }
      if (p.startsWith('/results/')) {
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
    expect(screen.getByText(/Doira \(keyingi savollar uchun\)/)).toBeTruthy()
  })

  it('stops a running analysis through the cancel endpoint', async () => {
    const started = recorded.split('\n\n')[0] + '\n\n'
    let release: (text: string) => void = () => {}
    const hold = new Promise<string>((resolve) => (release = resolve))
    const calls = stubApi({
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
  })

  it('explains a missing API key and disables the composer', async () => {
    stubApi({ configured: false })
    renderPage()
    expect(await screen.findByText('AI tahlilchi sozlanmagan')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Yuborish' }).hasAttribute('disabled')).toBe(true)
    expect(screen.getByRole('button', { name: 'Shu savolni berish' }).hasAttribute('disabled')).toBe(true)
  })
})

describe('block registry', () => {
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
