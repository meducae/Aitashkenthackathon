// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { configure, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import type { ObservationDatasetOut } from '../../api/generated/contracts'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { NARXSTAT, NARXTAHLIL, SIAT, SIAT_SERIES, lineageOf, observationsResult } from './fixtures.test-helpers'
import LocalMarketsPage from './LocalMarketsPage'
import { useLocalSelection } from './selection'

// These pages chain several mocked requests (dataset, observations, lineage, source rows); on a loaded machine the
// default 1 s wait has run out before the last one rendered. A ceiling, not a delay: fast renders pass at once.
configure({ asyncUtilTimeout: 5000 })

// jsdom has no canvas; the chart host renders its accessible name only. jsdom has no WebGL either, so the map area
// takes its no-WebGL path and the dated table carries the selection (the fallback under test).
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

// The hypotheses entry in the evidence sheet reads permissions; none by default (the entry stays hidden).
const permissions = vi.hoisted(() => new Set<string>())
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))

beforeAll(() => installLayoutStubs())
afterEach(() => {
  vi.unstubAllGlobals()
  permissions.clear()
  posts.length = 0
})

type Reply = { status?: number; body: unknown }
type Handler = (url: URL) => Reply

/** Bodies of POST requests (the only write here: a case created from the evidence sheet). */
const posts: { path: string; body: unknown }[] = []

function stubApi(handler: Handler) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const url = new URL(input, 'http://localhost')
      calls.push(url)
      if (init?.method === 'POST') {
        posts.push({ path: url.pathname, body: JSON.parse(String(init.body)) })
        return new Response(JSON.stringify({ id: 'case-1', status: 'open' }), { status: 201, headers: { 'Content-Type': 'application/json' } })
      }
      const { status = 200, body } = handler(url)
      return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}

const notFound: Reply = { status: 404, body: { title: 'Not Found', status: 404, detail: 'Not Found', code: 'not_found' } }

function api({ datasets = [NARXSTAT, NARXTAHLIL, SIAT], observations }: { datasets?: ObservationDatasetOut[]; observations?: Handler } = {}): Handler {
  return (url) => {
    const p = url.pathname
    if (p.endsWith('/observations/datasets')) {
      const id = url.searchParams.get('product_id')
      return { body: id ? datasets.filter((d) => d.product_keys.some((k) => k.product_key.startsWith(`${id}~`))) : datasets }
    }
    if (p.endsWith('/geographic-markets/observations')) {
      if (observations) return observations(url)
      // As the service answers: only district_average has district rows; any other type is refused.
      const priceType = url.searchParams.get('price_type')
      if (priceType && priceType !== 'district_average') {
        return { status: 422, body: { title: 'Unprocessable', status: 422, detail: `«${priceType}» narx turi bu mahsulotning tuman kuzatuvlarida yo‘q`, code: 'unknown_price_type' } }
      }
      return { body: observationsResult() }
    }
    if (p.endsWith('/sources/lineage')) {
      const lineage = lineageOf(url.searchParams.get('observation_id') ?? '')
      return lineage ? { body: lineage } : notFound
    }
    if (p.endsWith('/sources/freshness')) return { body: [] }
    if (p.endsWith('/observations/series')) return { body: SIAT_SERIES }
    return notFound
  }
}

function Where() {
  const location = useLocation()
  return (
    <>
      <p data-testid="where">{location.search}</p>
      <p data-testid="path">{location.pathname}</p>
    </>
  )
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/hududlar" element={<LocalMarketsPage />} />
        </Routes>
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

/** Text with the narrow no-break group separator as a plain space. */
const plain = (s: string | null | undefined) => (s ?? '').replace(/ | /g, ' ').replace(/\s+/g, ' ').trim()
const where = () => new URLSearchParams(screen.getByTestId('where').textContent ?? '')

async function districtTable() {
  return screen.findByRole('table', { name: /^Tumanlar · Shakar/ })
}

function rowOf(table: HTMLElement, district: string) {
  return within(table).getByRole('rowheader', { name: district }).closest('tr')!
}

describe('LocalMarketsPage', () => {
  it('opens on the latest observed week of sugar, with every Tashkent district in the dated table', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar')
    const table = await districtTable()
    expect(plain(screen.getByText(/· 25-noyabr 2026/, { selector: 'p' }).textContent)).toBe('Shakar · 25-noyabr 2026')
    expect(within(table).getAllByRole('row')).toHaveLength(1 + 12)
    expect(plain(rowOf(table, 'Yashnobod').textContent)).toBe('Yashnobod12 917 so‘m/kg▼ −83pasayish, −83 so‘m/kg18.11.20264515-satr')
    expect(plain(rowOf(table, 'Mirobod').textContent)).toContain('12 250 so‘m/kg= 0')
    expect(plain(rowOf(table, 'Bektemir').textContent)).toBe('BektemirBu davrda kuzatuv yo‘q')
    // No WebGL in jsdom: the map says so and the table carries the same selection.
    expect(screen.getByText('Xarita ko‘rsatilmadi')).toBeTruthy()
    expect(screen.getByText(/© OpenStreetMap contributors/)).toBeTruthy()
    // The district rows come from the observations endpoint, product sugar of narxstat_weekly, Tashkent only. No price
    // type is sent: the dataset's primary type (average_market) is the region level, and the service picks the one
    // type that has district rows.
    const request = calls.find((u) => u.pathname.endsWith('/geographic-markets/observations'))!
    expect(Object.fromEntries(request.searchParams)).toEqual({
      dataset_id: 'narxstat_weekly',
      product_key: 'sugar~0c1d2e3f',
      region_id: 'toshkent_shahri',
    })
  })

  it('never reads the quarantined narxtahlil.uz dataset, its rows or its lineage', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?tuman=1726290')
    await screen.findByText(/Farq shu ikki manba satridan olingan/)
    expect(calls.some((u) => u.searchParams.get('dataset_id') === 'narxtahlil_districts')).toBe(false)
    expect(calls.filter((u) => u.pathname.endsWith('/sources/lineage')).every((u) => u.searchParams.get('dataset_id') === 'narxstat_weekly')).toBe(true)
  })

  it('opens Yashnobod’s evidence: −83 so‘m from the service, checked against both source rows', async () => {
    stubApi(api())
    renderAt('/hududlar?tuman=1726290')
    const sheet = await screen.findByRole('article', { name: 'Shakar, Yashnobod' })
    expect(plain(within(sheet).getByText('12 917', { exact: false }).textContent)).toBe('12 917')
    expect(within(sheet).getByText('so‘m/kg', { selector: 'span' })).toBeTruthy()
    const change = within(sheet).getByText(/oldingi kuzatuv 18-noyabr 2026/).closest('p')!
    // Seen: «▼ −83 so‘m · oldingi kuzatuv 18-noyabr 2026»; heard: «pasayish, −83 so‘m/kg».
    expect(plain(change.textContent)).toBe('▼ −83 so‘mpasayish, −83 so‘m/kg · oldingi kuzatuv 18-noyabr 2026')
    expect(plain(within(sheet).getByText(/Aniq farq/).textContent)).toBe(
      'Aniq farq: −83.333333333334 so‘m/kg (manba qatorlaridan qayta hisoblangan); butun so‘mgacha yaxlitlangan, yarmi juft songa.',
    )
    // Both stored rows: file, line, sha256 and the verbatim narx_som text.
    await within(sheet).findByText('narxtahlil-2026-11-25.csv')
    expect(within(sheet).getByText('4515')).toBeTruthy()
    expect(within(sheet).getByText('6da1e8441ca08dd5…')).toBeTruthy()
    expect(await within(sheet).findByText('narxtahlil-2026-11-18.csv')).toBeTruthy()
    expect(within(sheet).getByText('4522')).toBeTruthy()
    const check = within(sheet).getByText(/Farq shu ikki manba satridan olingan/).closest('p')!
    expect(check.dataset.agrees).toBe('true')
    expect(plain(check.textContent)).toBe(
      'Farq shu ikki manba satridan olingan: 4515-satr 12916.666666666666 − 4522-satr 13000 = −83.333333333334 so‘m/kg.',
    )
    const chart = within(sheet).getAllByRole('img').find((el) => el.getAttribute('aria-label')?.startsWith('Shakar, Yashnobod'))
    expect(plain(chart?.getAttribute('aria-label'))).toBe('Shakar, Yashnobod: 11-noyabr 13 000, 18-noyabr 13 000, 25-noyabr 12 917 so‘m/kg')
  })

  it('flags a source row that does not hold the published text', async () => {
    stubApi((url) => {
      if (url.pathname.endsWith('/sources/lineage') && url.searchParams.get('observation_id')?.includes('2026-11-16')) {
        const lineage = lineageOf(url.searchParams.get('observation_id')!)!
        return { body: { ...lineage, raw: { ...lineage.raw, narx_som: '12999' } } }
      }
      return api()(url)
    })
    renderAt('/hududlar?tuman=1726290')
    const check = await screen.findByText(/Manba satrlari xizmat farqiga mos kelmadi/)
    expect(check.closest('p')!.dataset.agrees).toBe('false')
  })

  it('selecting another district updates the value and the source together', async () => {
    stubApi(api())
    renderAt('/hududlar?tuman=1726290')
    await screen.findByText(/Farq shu ikki manba satridan olingan/)
    fireEvent.click(within(await districtTable()).getByRole('button', { name: 'Chilonzor' }))
    expect(where().get('tuman')).toBe('1726294')
    const sheet = await screen.findByRole('article', { name: 'Shakar, Chilonzor' })
    expect(plain(within(sheet).getByText(/oldingi kuzatuv/).closest('p')!.textContent)).toContain('= 0 so‘m')
    expect(await within(sheet).findByText('4516')).toBeTruthy()
    expect(within(sheet).queryByText('4515')).toBeNull()
  })

  it('steps the date strip between observed weeks only, by keyboard', async () => {
    stubApi(api())
    renderAt('/hududlar?tuman=1726290')
    const strip = await screen.findByRole('radiogroup', { name: 'Kuzatuv sanasi' })
    const stops = within(strip).getAllByRole('radio')
    expect(stops.map((s) => plain(s.textContent).split(',')[0])).toEqual(['11-noyabr2026', '18-noyabr2026', '25-noyabr2026'])
    expect(stops[2].getAttribute('aria-checked')).toBe('true')
    expect(stops[2].tabIndex).toBe(0)
    expect(stops[0].tabIndex).toBe(-1)
    fireEvent.keyDown(stops[2], { key: 'ArrowLeft' })
    expect(where().get('davr')).toBe('2026-11-16')
    await waitFor(() => expect(plain(screen.getByText(/oldingi kuzatuv 11-noyabr 2026/).closest('p')!.textContent)).toContain('= 0 so‘m'))
    expect(document.activeElement).toBe(within(strip).getAllByRole('radio')[1])
    fireEvent.keyDown(within(strip).getAllByRole('radio')[1], { key: 'Home' })
    expect(where().get('davr')).toBe('2026-11-09')
    expect(await screen.findByText('Bu tumanning birinchi kuzatilgan davri: oldingi qiymat yo‘q.')).toBeTruthy()
  })

  it('shows a gap between observed weeks as a gap, never as a stop', async () => {
    const rows = (await import('./fixtures.test-helpers')).SOURCE_ROWS.filter((r) => r.period !== '2026-11-16')
    stubApi(api({ observations: () => ({ body: observationsResult({ rows }) }) }))
    renderAt('/hududlar')
    const strip = await screen.findByRole('radiogroup', { name: 'Kuzatuv sanasi' })
    expect(within(strip).getAllByRole('radio')).toHaveLength(2)
    expect(within(strip).getByText('1 hafta kuzatilmagan')).toBeTruthy()
    expect(within(strip).getAllByRole('radio')[1].textContent).toContain('undan oldin 1 hafta kuzatilmagan')
  })

  it('states the SIAT monthly against weekly mismatch beside, never inside, the district values', async () => {
    stubApi(api())
    renderAt('/hududlar')
    const panel = await screen.findByRole('region', { name: /Shahar miqyosi: SIAT/ })
    await waitFor(() =>
      expect(plain(within(panel).getByText(/Davrlar mos emas/).textContent)).toBe(
        'Davrlar mos emas: bu manba oylik (oxirgi oy okt 2026), tuman narxlari haftalik (tanlangan kuzatuv: 25-noyabr 2026). Ular bitta songa birlashtirilmaydi va bir-biridan hisoblanmaydi.',
      ),
    )
    // Its own class, unit and source; never a district value.
    expect(within(panel).getByText('12 211 000', { exact: false, normalizer: plain })).toBeTruthy()
    expect(within(panel).getAllByText('so‘m/t').length).toBeGreaterThan(0)
  })

  it('keeps the synthetic mode label above every state', async () => {
    stubApi(api({ datasets: [SIAT] }))
    renderAt('/hududlar?eval=1')
    expect(await screen.findByText('Joriy snapshotda narx.stat.uz haftalik tuman narxlari yo‘q.', { exact: false })).toBeTruthy()
    expect(screen.getByText('Sintetik baholash rejimi')).toBeTruthy()
  })

  it('says so when the link names a product this dataset does not have, and never shows another product instead', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?eval=1&mahsulot=sugar~00000000')
    expect(await screen.findByText('So‘ralgan mahsulot topilmadi')).toBeTruthy()
    expect(screen.getByText(/Havoladagi «sugar~00000000» mahsuloti .* to‘plamida yo‘q\. Uning o‘rniga boshqa mahsulot ko‘rsatilmadi/)).toBeTruthy()
    expect(screen.getByText('Sintetik baholash rejimi')).toBeTruthy()
    expect(screen.queryByRole('table', { name: /^Tumanlar/ })).toBeNull()
    expect(calls.some((u) => u.pathname.endsWith('/geographic-markets/observations'))).toBe(false)
    expect(where().get('mahsulot')).toBe('sugar~00000000')
    fireEvent.click(screen.getByRole('button', { name: 'Asosiy mahsulotni ko‘rsatish' }))
    expect(await districtTable()).toBeTruthy()
    expect(where().get('mahsulot')).toBeNull()
    expect(where().get('eval')).toBe('1')
  })

  it('says which week it shows when the link names a week without observations, and when it names an unknown district', async () => {
    stubApi(api())
    renderAt('/hududlar?davr=2020-01-06&tuman=1726999')
    await districtTable()
    const notice = screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!
    expect(notice).toBeTruthy()
    expect(plain(notice.textContent)).toMatch(/6-yanvar 2020 haftasida bu mahsulot kuzatilmagan: 25-noyabr 2026 kuzatuvi ko‘rsatilmoqda\./)
    expect(plain(notice.textContent)).toContain('«1726999» kodi Toshkent tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.')
  })

  it('treats a malformed product key in the link like an unknown one: said so, nothing requested, nothing swapped', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?mahsulot=a%20b')
    expect(await screen.findByText('So‘ralgan mahsulot topilmadi')).toBeTruthy()
    expect(screen.getByText('Havoladagi «a b» mahsulot kaliti emas. Uning o‘rniga boshqa mahsulot ko‘rsatilmadi: ro‘yxatdan mahsulot tanlang.')).toBeTruthy()
    expect(calls.some((u) => u.pathname.endsWith('/geographic-markets/observations'))).toBe(false)
    expect(screen.queryByRole('table', { name: /^Tumanlar/ })).toBeNull()
    expect(where().get('mahsulot')).toBe('a b')
    fireEvent.click(screen.getByRole('button', { name: 'Asosiy mahsulotni ko‘rsatish' }))
    expect(await districtTable()).toBeTruthy()
    expect(where().get('mahsulot')).toBeNull()
  })

  it('keeps a rejected week and district in the link behind a missing product, and says so once a product is shown', async () => {
    stubApi(api())
    renderAt('/hududlar?mahsulot=nope&davr=2026-13-45&tuman=abc')
    expect(await screen.findByText('So‘ralgan mahsulot topilmadi')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Asosiy mahsulotni ko‘rsatish' }))
    const table = await districtTable()
    expect(where().get('mahsulot')).toBeNull()
    expect(where().get('davr')).toBe('2026-13-45')
    expect(where().get('tuman')).toBe('abc')
    const notice = () => plain(screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!.textContent)
    expect(notice()).toContain('Havoladagi «2026-13-45» sana emas: 25-noyabr 2026 kuzatuvi ko‘rsatilmoqda.')
    expect(notice()).toContain('«abc» kodi Toshkent tumanlari ro‘yxatida yo‘q')
    // Picking a district replaces only the rejected district; the rejected week and its line stay.
    fireEvent.click(within(table).getByRole('button', { name: 'Chilonzor' }))
    expect(where().get('tuman')).toBe('1726294')
    expect(where().get('davr')).toBe('2026-13-45')
    await waitFor(() => expect(notice()).not.toContain('«abc»'))
    expect(notice()).toContain('Havoladagi «2026-13-45» sana emas')
    // Picking a week replaces the rejected week: nothing rejected is left, and neither is the notice.
    fireEvent.click(within(screen.getByRole('radiogroup', { name: 'Kuzatuv sanasi' })).getAllByRole('radio')[1])
    expect(where().get('davr')).toBe('2026-11-16')
    await waitFor(() => expect(screen.queryByText('Havoladagi tanlov topilmadi')).toBeNull())
  })

  it('says a link date that is no calendar day is not a date, verbatim, and shows the latest week', async () => {
    stubApi(api())
    renderAt('/hududlar?davr=2026-13-45&tuman=17262%3Cb%3E')
    await districtTable()
    const notice = screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!
    expect(plain(notice.textContent)).toContain('Havoladagi «2026-13-45» sana emas: 25-noyabr 2026 kuzatuvi ko‘rsatilmoqda.')
    expect(plain(notice.textContent)).toContain('«17262<b>» kodi Toshkent tumanlari ro‘yxatida yo‘q')
    expect(notice.textContent).not.toContain('undefined')
    expect(notice.querySelector('b')).toBeNull()
  })

  it('shows no such notice for a link whose week and district exist', async () => {
    stubApi(api())
    renderAt('/hududlar?davr=2026-11-23&tuman=1726290')
    await districtTable()
    expect(screen.queryByText('Havoladagi tanlov topilmadi')).toBeNull()
  })

  it('shows a service refusal as an error, not as an empty map', async () => {
    stubApi(
      api({
        observations: () => ({
          status: 422,
          body: { title: 'Unprocessable', status: 422, detail: 'Bir tumanda bir davrda ikki birlik: o‘rtacha olinmaydi.', code: 'several_units_per_district' },
        }),
      }),
    )
    renderAt('/hududlar')
    expect(await screen.findByText('Tuman kuzatuvlari yuklanmadi')).toBeTruthy()
    expect(screen.getByText(/ikki birlik/)).toBeTruthy()
  })

  it('keeps a rejected link value through unrelated updates, verbatim, until that value itself changes', () => {
    function Updates() {
      const [, update, rejected] = useLocalSelection()
      return (
        <>
          <p data-testid="rejected">{JSON.stringify(rejected)}</p>
          <button type="button" onClick={() => update({ soato: '1726294' })}>
            tuman
          </button>
          <button type="button" onClick={() => update({ productKey: null })}>
            mahsulot
          </button>
        </>
      )
    }
    render(
      <MemoryRouter initialEntries={['/hududlar?mahsulot=a%20b&davr=2026-13-45&tuman=abc&eval=1']}>
        <Routes>
          <Route path="/hududlar" element={<Updates />} />
        </Routes>
        <Where />
      </MemoryRouter>,
    )
    expect(JSON.parse(screen.getByTestId('rejected').textContent!)).toEqual({ productKey: 'a b', period: '2026-13-45', soato: 'abc' })
    fireEvent.click(screen.getByRole('button', { name: 'tuman' }))
    expect(Object.fromEntries(where())).toEqual({ mahsulot: 'a b', davr: '2026-13-45', tuman: '1726294', eval: '1' })
    fireEvent.click(screen.getByRole('button', { name: 'mahsulot' }))
    expect(Object.fromEntries(where())).toEqual({ davr: '2026-13-45', tuman: '1726294', eval: '1' })
    expect(JSON.parse(screen.getByTestId('rejected').textContent!)).toEqual({ productKey: null, period: '2026-13-45', soato: null })
  })

  it('keeps both of two quick selection updates (date, then district)', () => {
    function TwoUpdates() {
      const [, update] = useLocalSelection()
      return (
        <button
          type="button"
          onClick={() => {
            update({ period: '2026-11-23' })
            update({ soato: '1726294' })
          }}
        >
          ikki
        </button>
      )
    }
    render(
      <MemoryRouter initialEntries={['/hududlar?davr=2026-11-16&tuman=1726290']}>
        <Routes>
          <Route path="/hududlar" element={<TwoUpdates />} />
        </Routes>
        <Where />
      </MemoryRouter>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'ikki' }))
    expect(where().get('davr')).toBe('2026-11-23')
    expect(where().get('tuman')).toBe('1726294')
  })
  it('offers no case entry without cases.create', async () => {
    stubApi(api())
    renderAt('/hududlar?tuman=1726290')
    const sheet = await screen.findByRole('article', { name: 'Shakar, Yashnobod' })
    await within(sheet).findByText(/Farq shu ikki manba satridan olingan/)
    expect(within(sheet).queryByRole('button', { name: 'Tekshiruv ochish' })).toBeNull()
  })

  it('opens a case for the shown change only after confirmation, scoped to one dataset, district and two periods', async () => {
    permissions.add('cases.create')
    stubApi(api())
    renderAt('/hududlar?tuman=1726290')
    const sheet = await screen.findByRole('article', { name: 'Shakar, Yashnobod' })
    fireEvent.click(await within(sheet).findByRole('button', { name: 'Tekshiruv ochish' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(dialog.textContent).toContain('Yashnobod · Shakar: mahalliy narx')
    expect(posts).toEqual([])
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tekshiruv ochish' }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].path).toBe('/api/v1/cases')
    const body = posts[0].body as Record<string, unknown>
    expect({ ...body, summary: plain(String(body.summary)) }).toEqual({
      title: 'Yashnobod · Shakar: mahalliy narx',
      summary:
        'Yashnobod tumani, Shakar: 13 000 → 12 917 so‘m/kg, 18-noyabr 2026 → 25-noyabr 2026; farq −83 so‘m/kg (aniq −83.333333333334). Manba: ' +
        NARXSTAT.label +
        '.',
      dataset_id: 'narxstat_weekly',
      product_key: NARXSTAT.product_keys[0].product_key,
      region_id: 'toshkent_shahri',
      entity_ids: ['narxstat:1726290'],
      market_id: 'district:toshkent_shahri:1726290',
      period_start: '2026-11-16',
      period_end: '2026-11-23',
      data_class: 'aggregated_observations',
      signal_ids: [],
    })
    await waitFor(() => expect(screen.getByTestId('path').textContent).toBe('/tekshiruvlar/case-1/gipotezalar'))
  })
})
