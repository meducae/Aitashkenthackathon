// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type React from 'react'
import { configure, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, MemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import type { ReplayLike } from './blocks'
import { EventSummary } from './EventSummary'
import { CASE, EVENT, RUN } from './fixtures.test-helpers'
import ReplayPage from './ReplayPage'
import { originMatches, parseIsoDate, readReplayKeys, replayHref } from './replayState'

vi.mock('../../charts/PriceChart', () => ({
  PriceChart: ({ title }: { title: string }) => <div role="img" aria-label={title} />,
}))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
afterEach(() => vi.unstubAllGlobals())
configure({ asyncUtilTimeout: 5000 })

const val = (series_key: string, price: string, ids: string[]) => ({ series_key, price, observation_ids: ids })
const series = (key: string, entity: string) => ({ series_key: key, entity_id: entity, entity_label: `Korxona ${entity}`, spec_label: '1 kg', region_id: null, price_unit_label: 'so‘m/kg' })
const day = (date: string, values: ReturnType<typeof val>[], signals: ReplayLike['frames'][number]['signals'] = []) => ({ date, trading_day: true, values, episodes: [], signals })

const REPLAY: ReplayLike = {
  context: { dataset_id: 'ds-1', dataset_label: 'Toshkent narxlari' },
  data_class: 'observed_public',
  product_key: 'sugar',
  price_type: 'retail_shelf',
  date_from: '2026-11-06',
  date_to: '2026-11-10',
  series: [series('s1', 'e1'), series('s2', 'e2')],
  series_total: 2,
  frames: [
    day('2026-11-06', [val('s1', '10000', ['o1']), val('s2', '9800', ['o2'])]),
    day('2026-11-09', [val('s1', '10500', ['o3'])], [{ signal_key: 'sig-1', kind: 'sudden_price_increase', title: 'Keskin oshish', series_key: 's1', priority_tier: 'high' }]),
    day('2026-11-10', [val('s1', '10600', ['o4'])]),
  ],
  limitations: [],
}

function stubReplay(answer: { status?: number; body: unknown } = { body: REPLAY }) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      const { status = 200, body } = url.pathname === '/api/v1/surveillance/replay' ? answer : { status: 404, body: { title: 'Not Found', status: 404, detail: 'Not Found', code: 'not_found' } }
      return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' } })
    }),
  )
  return calls
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter([{ path: '/qayta-korish', element: <ReplayPage /> }], { initialEntries: [path] })
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return router
}

const BASE = '/qayta-korish?dataset_id=ds-1&product_key=sugar&price_type=retail_shelf'
const readout = () => screen.getByText(/\d+ \/ \d+ kuzatuv sanasi/).closest('p') as HTMLElement

describe('the replay’s terminal state', () => {
  it('drops values that do not parse and names the keys the replay does not apply', () => {
    const k = readReplayKeys(new URLSearchParams('dataset_id=ds-1&product_key=sugar&price_type=+&from=2026-02-30&to=2026-11-10&frame=10.11.2026&event=hodisa&origin=real&region=1726&range=1M&case=c-1'))
    expect(k).toMatchObject({ dataset_id: 'ds-1', product_key: 'sugar', price_type: null, from: null, to: '2026-11-10', frame: null, event: null, origin: null, case: 'c-1' })
    // `to` overrides `range`, so only the region is not applied.
    expect(k.unapplied).toEqual(['region'])
    expect(readReplayKeys(new URLSearchParams('range=1M&layer=x')).unapplied).toEqual(['range', 'layer'])
    // A reversed period is not a period.
    expect(readReplayKeys(new URLSearchParams('from=2026-11-10&to=2026-11-01'))).toMatchObject({ from: null, to: null })
    expect(readReplayKeys(new URLSearchParams('event=signal:sig-1&origin=observed'))).toMatchObject({ event: 'signal:sig-1', origin: 'observed' })
    // Ids and events follow web's terminal-state patterns: a slash or a space does not parse.
    expect(readReplayKeys(new URLSearchParams('product_key=a/b&entity=e 1&event=signal:a b'))).toMatchObject({ product_key: null, entity: null, event: null })
    expect(parseIsoDate('2026-11-06')).toBe('2026-11-06')
    expect(parseIsoDate('2026-1-6')).toBeNull()
  })

  it('matches one origin to its data classes and links a replay in the shared keys', () => {
    expect(originMatches('observed', 'observed_public')).toBe(true)
    expect(originMatches('observed', 'synthetic_evaluation')).toBe(false)
    expect(originMatches('synthetic', 'synthetic_evaluation')).toBe(true)
    expect(replayHref({ dataset_id: 'ds 1', product_key: 'sugar', price_type: 'executed', from: '2026-11-01', to: null, case: 'c-1' })).toBe(
      '/qayta-korish?dataset_id=ds+1&product_key=sugar&price_type=executed&from=2026-11-01&case=c-1',
    )
  })
})

describe('/qayta-korish', () => {
  it('asks the replay API for the keyed series and writes the frame: steps replace the entry, an event pushes one', async () => {
    const calls = stubReplay()
    const router = renderAt(`${BASE}&from=2026-11-06&to=2026-11-10`)
    expect((await screen.findAllByText(/Toshkent narxlari · sugar · do‘kon peshtaxta narxi/)).length).toBe(1)
    expect(Object.fromEntries(calls[0].searchParams)).toEqual({ dataset_id: 'ds-1', product_key: 'sugar', price_type: 'retail_shelf', date_from: '2026-11-06', date_to: '2026-11-10' })
    expect(readout().textContent).toContain('06.11.2026 · 1 / 3')

    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kuzatuv' }))
    expect(router.state.location.search).toContain('frame=2026-11-09')
    expect(router.state.historyAction).toBe('REPLACE')
    expect(readout().textContent).toContain('09.11.2026 · 2 / 3')

    fireEvent.click(within(screen.getByRole('list', { name: 'Takrorlash hodisalari' })).getByRole('button'))
    expect(router.state.historyAction).toBe('PUSH')
    expect(new URLSearchParams(router.state.location.search).get('event')).toBe('signal:sig-1')
    expect(calls).toHaveLength(1)
  })

  it('opens an event chosen elsewhere on its date, and says what it cannot apply', async () => {
    stubReplay()
    renderAt(`${BASE}&event=signal:sig-1&region=1726&entity=e9`)
    await screen.findByText(/2 \/ 3 kuzatuv sanasi/)
    expect(readout().textContent).toContain('09.11.2026 · 2 / 3')
    expect(within(screen.getByRole('list', { name: 'Takrorlash hodisalari' })).getByRole('button').getAttribute('aria-current')).toBe('true')
    expect(screen.getByText('Bu ko‘rinishda qo‘llanmagan kalitlar: region.')).toBeTruthy()
    expect(screen.getByText('Tanlangan korxona (e9) bu takrorlash qatorlarida yo‘q.')).toBeTruthy()
  })

  it('says when an event is not in this replay, and when the frame is not a recorded date', async () => {
    stubReplay()
    renderAt(`${BASE}&event=event:ev-1&frame=2026-11-07`)
    expect(await screen.findByText('Tanlangan hodisa (event:ev-1) bu takrorlashda yo‘q.')).toBeTruthy()
    expect(screen.getByText(/07\.11\.2026 bu qatorlarda kuzatuv sanasi emas/)).toBeTruthy()
  })

  it('names the missing keys and asks for nothing', () => {
    const calls = stubReplay()
    renderAt('/qayta-korish?product_key=sugar')
    expect(screen.getByText(/Havolada ma’lumotlar to‘plami, narx turi ko‘rsatilmagan/)).toBeTruthy()
    expect(screen.queryByText(/dataset_id|price_type/)).toBeNull()
    expect(calls).toHaveLength(0)
  })

  it('refuses a simulated origin without asking', () => {
    const calls = stubReplay()
    renderAt(`${BASE}&origin=simulated&run=r-1`)
    expect(screen.getByText('Takrorlash simulyatsiyani ko‘rsatmaydi')).toBeTruthy()
    expect(screen.getByText('Bu ko‘rinishda qo‘llanmagan kalitlar: run.')).toBeTruthy()
    expect(calls).toHaveLength(0)
  })

  it('never shows another origin’s data in place of the requested one', async () => {
    stubReplay({ body: { ...REPLAY, data_class: 'synthetic_evaluation' } })
    renderAt(`${BASE}&origin=observed`)
    expect(await screen.findByText('Manba tanlangan kelib chiqishga mos emas')).toBeTruthy()
    expect(screen.queryByText(/kuzatuv sanasi ·/)).toBeNull()
  })

  it('shows the interim note while the replay endpoint is not deployed, and the permission it needs', async () => {
    stubReplay({ status: 404, body: { title: 'Not Found', status: 404, detail: 'Not Found', code: 'not_found' } })
    renderAt(BASE)
    expect(await screen.findByText('Bozorni takrorlash: xizmat hali ulanmagan')).toBeTruthy()
  })

  it('says a series without stored observations has no replay, without an error or a retry', async () => {
    stubReplay({ status: 422, body: { title: 'Unprocessable', status: 422, detail: 'Bu mahsulot va narx turi bo‘yicha kuzatuv topilmadi.', code: 'unknown_series' } })
    renderAt(BASE)
    expect(await screen.findByText('Bu qator uchun takrorlash yo‘q')).toBeTruthy()
    expect(screen.queryByText('Takrorlash yuklanmadi')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Qayta urinish' })).toBeNull()
  })

  it('names the permission when the replay is refused', async () => {
    stubReplay({ status: 403, body: { title: 'Forbidden', status: 403, detail: 'signals.read', code: 'forbidden' } })
    renderAt(BASE)
    expect(await screen.findByText('Bozorni takrorlash: ruxsat yo‘q')).toBeTruthy()
  })
})

/** The strip in a router with a fresh query client: its dataset names come from the sources catalogue. */
const inStrip = (ui: React.ReactNode) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter>{ui}</MemoryRouter>
  </QueryClientProvider>
)

describe('the event strip while the replay is hidden', () => {
  it('links nowhere to /qayta-korish, so no core screen leads to a hidden area (docs/PRODUCT.md)', () => {
    const { container } = render(inStrip(<EventSummary event={EVENT} caseRef={CASE} run={null} />))
    expect(screen.queryByRole('link', { name: 'Bozorni takrorlash' })).toBeNull()
    expect(container.querySelector('a[href*="qayta-korish"]')).toBeNull()
  })

  it('gives the detector and the methodology by version number, not by their ids', () => {
    const { container } = render(inStrip(<EventSummary event={{ ...EVENT, detector_version: 'uzex_daily_surveillance/1' }} caseRef={CASE} run={{ ...RUN, methodology_version: 'hypotheses/1.0.0' }} />))
    expect(container.textContent).toMatch(/detektor 1 · snapshot/)
    expect(container.textContent).toMatch(/metodika 1\.0\.0/)
    expect(container.textContent).not.toMatch(/uzex_daily_surveillance|hypotheses\//)
  })

  it('carries the event’s own context onward, built from the event alone, so nothing stale carries over (directive 14 §9)', () => {
    const href = (name: string) => screen.getByRole('link', { name }).getAttribute('href') ?? ''
    const query = (url: string) => Object.fromEntries(new URLSearchParams(url.split('?')[1]))
    const { rerender } = render(inStrip(<EventSummary event={EVENT} caseRef={CASE} run={null} />))
    expect(href('Narx qatori')).toBe('/uzex/E1?dataset=test_dataset&product=test%7Eproduct&price_type=range_min&date=2026-11-04')
    expect(query(href('Narx izohi'))).toEqual({ dataset: 'test_dataset', product: 'test~product', entity: 'E1', price_type: 'range_min', start: '2026-11-03', end: '2026-11-04' })
    expect(href('AI tahlilchidan so‘rash').startsWith('/ai-analyst?')).toBe(true)
    expect(query(href('AI tahlilchidan so‘rash'))).toMatchObject({ ask: 'price_movement', dataset_id: 'test_dataset', product_key: 'test~product', event: 'event:ev-1' })
    // Another event: only its own keys, none of the first one's.
    rerender(inStrip(<EventSummary event={{ ...EVENT, event_id: 'ev-2', enterprise_ids: ['E2'], source_dataset_ids: ['ds_2'], data_origin: 'synthetic_evaluation' }} caseRef={CASE} run={null} />))
    for (const name of ['Narx qatori', 'Narx izohi', 'AI tahlilchidan so‘rash']) expect(href(name)).not.toMatch(/E1|test_dataset|ev-1/)
    expect(query(href('Narx qatori'))).toMatchObject({ dataset: 'ds_2', eval: '1' })
    expect(query(href('Narx izohi'))).toMatchObject({ dataset: 'ds_2', entity: 'E2', eval: '1' })
    // Several datasets or enterprises: no link pins a series that does not exist.
    rerender(inStrip(<EventSummary event={{ ...EVENT, source_dataset_ids: ['a', 'b'] }} caseRef={CASE} run={null} />))
    expect(screen.queryByRole('link', { name: 'Narx qatori' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'Narx izohi' })).toBeNull()
    rerender(inStrip(<EventSummary event={{ ...EVENT, enterprise_ids: ['E1', 'E2'] }} caseRef={CASE} run={null} />))
    expect(screen.queryByRole('link', { name: 'Narx qatori' })).toBeNull()
    expect(query(href('Narx izohi')).entity).toBeUndefined()
  })

  it('names the dataset by its catalogue label, the registry status and the calendar in words; ids only as tooltips (directive 14 §15)', async () => {
    vi.stubGlobal('fetch', async (input: string) =>
      String(input).includes('/api/v1/sources/datasets')
        ? new Response(JSON.stringify([{ dataset_id: 'test_dataset', label: 'Sinov to‘plami' }]), { status: 200, headers: { 'content-type': 'application/json' } })
        : new Response('{}', { status: 404, headers: { 'content-type': 'application/json' } }),
    )
    const event = {
      ...EVENT,
      regulatory_entries: [{ registry_id: 'essential_goods', entry_id: 'e-9', position: '9', official_name: 'Шакар', entry_status: 'verified_from_source', document_version_id: 'd-1' }],
      observation_coverage: { ...EVENT.observation_coverage, calendar_basis: 'trading_calendar:test_dataset:observed' },
    }
    const { container } = render(inStrip(<EventSummary event={event} caseRef={CASE} run={null} />))
    expect((await screen.findByText('Sinov to‘plami')).getAttribute('title')).toBe('test_dataset')
    expect(screen.getByText('(manbadan tasdiqlangan)').getAttribute('title')).toBe('verified_from_source')
    expect(screen.getByTitle('trading_calendar:test_dataset:observed').textContent).toMatch(/savdo kalendari, kuzatilgan savdo kunlari/)
    expect(container.textContent).not.toMatch(/verified_from_source|trading_calendar|test_dataset/)
  })
})
