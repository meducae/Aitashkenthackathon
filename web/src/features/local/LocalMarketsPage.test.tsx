// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, configure, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import type { ObservationDatasetOut } from '../../api/generated/contracts'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { districtsOf } from './districtIndex'
import { ANDIJON_ROWS, JIZZAX_ROWS, NARXSTAT, NARXTAHLIL, SIAT, SIAT_SERIES, lineageOf, observationsResult, regionsResult } from './fixtures.test-helpers'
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

function api({
  datasets = [NARXSTAT, NARXTAHLIL, SIAT],
  observations,
  regions,
}: { datasets?: ObservationDatasetOut[]; observations?: Handler; regions?: Handler } = {}): Handler {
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
      // Each region's own district rows: Toshkent shahri's and Andijon's real rows, none elsewhere.
      const regionId = url.searchParams.get('region_id') ?? ''
      if (regionId === 'andijon') return { body: observationsResult({ rows: ANDIJON_ROWS, regionId }) }
      if (regionId === 'jizzax') return { body: observationsResult({ rows: JIZZAX_ROWS, regionId }) }
      return { body: regionId === 'toshkent_shahri' ? observationsResult() : observationsResult({ rows: [], regionId }) }
    }
    if (p.endsWith('/observations/regions')) {
      if (regions) return regions(url)
      // As the service answers today: the region rows' snapshot value only.
      return { body: regionsResult({ period: url.searchParams.get('period') }) }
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
  const navigate = useNavigate()
  return (
    <>
      <p data-testid="where">{location.search}</p>
      <p data-testid="path">{location.pathname}</p>
      <button type="button" onClick={() => navigate(-1)}>
        Brauzerda orqaga
      </button>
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

async function districtTable(region = 'Toshkent shahri') {
  return screen.findByRole('table', { name: new RegExp(`^${region} tumanlari · Shakar`) })
}

function rowOf(table: HTMLElement, district: string) {
  return within(table).getByRole('rowheader', { name: district }).closest('tr')!
}

describe('LocalMarketsPage', () => {
  it('opens Toshkent shahri on the latest observed week of sugar, with every district in the dated table', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?viloyat=1726')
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
    renderAt('/hududlar?viloyat=1726')
    const strip = await screen.findByRole('radiogroup', { name: 'Kuzatuv sanasi' })
    expect(within(strip).getAllByRole('radio')).toHaveLength(2)
    expect(within(strip).getByText('1 hafta kuzatilmagan')).toBeTruthy()
    expect(within(strip).getAllByRole('radio')[1].textContent).toContain('undan oldin 1 hafta kuzatilmagan')
  })

  it('states the SIAT monthly against weekly mismatch beside, never inside, the district values', async () => {
    stubApi(api())
    renderAt('/hududlar?viloyat=1726')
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
    renderAt('/hududlar?eval=1&viloyat=1726&mahsulot=sugar~00000000')
    expect(await screen.findByText('So‘ralgan mahsulot topilmadi')).toBeTruthy()
    expect(screen.getByText(/Havoladagi «sugar~00000000» mahsuloti .* to‘plamida yo‘q\. Uning o‘rniga boshqa mahsulot ko‘rsatilmadi/)).toBeTruthy()
    expect(screen.getByText('Sintetik baholash rejimi')).toBeTruthy()
    expect(screen.queryByRole('table', { name: /tumanlari ·/ })).toBeNull()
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
    expect(plain(notice.textContent)).toMatch(/6-yanvar 2020 haftasida bu mahsulot Toshkent shahri tumanlarida kuzatilmagan: 25-noyabr 2026 kuzatuvi ko‘rsatilmoqda\./)
    expect(plain(notice.textContent)).toContain('«1726999» kodi Toshkent shahri tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.')
  })

  it('treats a malformed product key in the link like an unknown one: said so, nothing requested, nothing swapped', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?viloyat=1726&mahsulot=a%20b')
    expect(await screen.findByText('So‘ralgan mahsulot topilmadi')).toBeTruthy()
    expect(screen.getByText('Havoladagi «a b» mahsulot kaliti emas. Uning o‘rniga boshqa mahsulot ko‘rsatilmadi: ro‘yxatdan mahsulot tanlang.')).toBeTruthy()
    expect(calls.some((u) => u.pathname.endsWith('/geographic-markets/observations') || u.pathname.endsWith('/observations/regions'))).toBe(false)
    expect(screen.queryByRole('table', { name: /tumanlari ·/ })).toBeNull()
    expect(where().get('mahsulot')).toBe('a b')
    fireEvent.click(screen.getByRole('button', { name: 'Asosiy mahsulotni ko‘rsatish' }))
    expect(await districtTable()).toBeTruthy()
    expect(where().get('mahsulot')).toBeNull()
  })

  it('keeps a rejected week and district in the link behind a missing product, and says so once a product is shown', async () => {
    stubApi(api())
    renderAt('/hududlar?mahsulot=nope&davr=2026-13-45&viloyat=1726&tuman=abc')
    expect(await screen.findByText('So‘ralgan mahsulot topilmadi')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Asosiy mahsulotni ko‘rsatish' }))
    const table = await districtTable()
    expect(where().get('mahsulot')).toBeNull()
    expect(where().get('davr')).toBe('2026-13-45')
    expect(where().get('tuman')).toBe('abc')
    const notice = () => plain(screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!.textContent)
    expect(notice()).toContain('Havoladagi «2026-13-45» sana emas: 25-noyabr 2026 kuzatuvi ko‘rsatilmoqda.')
    expect(notice()).toContain('Havoladagi «abc» tuman kodi emas: hech qaysi tuman tanlanmagan.')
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
    renderAt('/hududlar?davr=2026-13-45&viloyat=1726&tuman=17262%3Cb%3E')
    await districtTable()
    const notice = screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!
    expect(plain(notice.textContent)).toContain('Havoladagi «2026-13-45» sana emas: 25-noyabr 2026 kuzatuvi ko‘rsatilmoqda.')
    expect(plain(notice.textContent)).toContain('Havoladagi «17262<b>» tuman kodi emas')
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
    renderAt('/hududlar?viloyat=1726')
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
    expect(JSON.parse(screen.getByTestId('rejected').textContent!)).toEqual({ productKey: 'a b', period: '2026-13-45', region: null, soato: 'abc' })
    fireEvent.click(screen.getByRole('button', { name: 'tuman' }))
    expect(Object.fromEntries(where())).toEqual({ mahsulot: 'a b', davr: '2026-13-45', tuman: '1726294', eval: '1' })
    fireEvent.click(screen.getByRole('button', { name: 'mahsulot' }))
    expect(Object.fromEntries(where())).toEqual({ davr: '2026-13-45', tuman: '1726294', eval: '1' })
    expect(JSON.parse(screen.getByTestId('rejected').textContent!)).toEqual({ productKey: null, period: '2026-13-45', region: null, soato: null })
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

describe('LocalMarketsPage: republic, region, district (directive 09 §11)', () => {
  const unknownSeries: Reply = {
    status: 422,
    body: { title: 'Unprocessable', status: 422, detail: 'Bu to‘plamda bunday mahsulot kaliti va narx turi yo‘q.', code: 'unknown_series' },
  }
  const republicTable = (week: string) => screen.findByRole('table', { name: `Shakar · ${week}` })

  it('opens on the republic: the stat agency’s own region rows of the newest week, ranked, with no district request', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar')
    const table = await republicTable('23–29-noyabr 2026 haftasi')
    expect(plain(screen.getByText(/· 23–29-noyabr 2026 haftasi/, { selector: 'p' }).textContent)).toBe('Shakar · 23–29-noyabr 2026 haftasi')
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(14)
    // Ranked by the region row's value: Navoiy highest, Toshkent viloyati lowest (so‘m/t: the service's snapshot unit).
    expect(plain(rows[0].textContent)).toMatch(/^Navoiy12 784 283/)
    expect(plain(rows[13].textContent)).toMatch(/^Toshkent viloyati11 697 292/)
    expect(plain(rowOf(table, 'Toshkent shahri').textContent)).toContain('▲')
    expect(screen.getByText('Narx, so‘m/t')).toBeTruthy()
    const request = calls.find((u) => u.pathname.endsWith('/observations/regions'))!
    expect(Object.fromEntries(request.searchParams)).toEqual({ dataset_id: 'narxstat_weekly', product_key: 'sugar~0c1d2e3f', price_type: 'average_market' })
    expect(calls.some((u) => u.pathname.endsWith('/geographic-markets/observations'))).toBe(false)
    // No breadcrumbs at the top level.
    expect(screen.queryByRole('link', { name: 'O‘zbekiston' })).toBeNull()
  })

  it('names the week by the source’s own day once the service gives it, in the source’s own unit', async () => {
    stubApi(api({ regions: (url) => ({ body: regionsResult({ period: url.searchParams.get('period'), published: true }) }) }))
    renderAt('/hududlar')
    const table = await republicTable('25-noyabr 2026')
    expect(plain(rowOf(table, 'Toshkent shahri').textContent)).toMatch(/^Toshkent shahri12 419▲/)
    expect(screen.getByText('Narx, so‘m/kg')).toBeTruthy()
  })

  it('opens a region as a new history entry, keeping the week, so Back returns to the republic', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?davr=2026-11-16')
    const republic = await republicTable('16–22-noyabr 2026 haftasi')
    fireEvent.click(within(republic).getByRole('button', { name: 'Andijon' }))
    expect(Object.fromEntries(where())).toEqual({ davr: '2026-11-16', viloyat: '1703' })
    const table = await districtTable('Andijon viloyati')
    // The region button is gone with the republic: focus is on the level shown, not lost to the document.
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('region', { name: 'Andijon viloyati' })))
    expect(within(table).getAllByRole('row')).toHaveLength(1 + districtsOf('1703').length)
    expect(plain(rowOf(table, 'Baliqchi').textContent)).toBe('Baliqchi12 600 so‘m/kg= 0o‘zgarmagan, 0 so‘m/kg11.11.20264393-satr')
    const request = calls.filter((u) => u.pathname.endsWith('/geographic-markets/observations')).at(-1)!
    expect(request.searchParams.get('region_id')).toBe('andijon')
    // SIAT's monthly city context belongs to Toshkent shahri only.
    expect(screen.queryByRole('region', { name: /Shahar miqyosi: SIAT/ })).toBeNull()
    expect(screen.getByRole('link', { name: 'O‘zbekiston' }).getAttribute('href')).toBe('/hududlar?davr=2026-11-16')
    fireEvent.click(screen.getByRole('button', { name: 'Brauzerda orqaga' }))
    expect(Object.fromEntries(where())).toEqual({ davr: '2026-11-16' })
    expect(await republicTable('16–22-noyabr 2026 haftasi')).toBeTruthy()
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('region', { name: 'O‘zbekiston' })))
  })

  it('replaces the history entry for a district or a week inside a region', async () => {
    stubApi(api())
    renderAt('/hududlar?viloyat=1703')
    const table = await districtTable('Andijon viloyati')
    fireEvent.click(within(table).getByRole('button', { name: 'Oltinko‘l' }))
    expect(Object.fromEntries(where())).toEqual({ viloyat: '1703', tuman: '1703202' })
    expect(await screen.findByRole('article', { name: 'Shakar, Oltinko‘l' })).toBeTruthy()
    // Back leaves /hududlar altogether: the district choice did not add an entry.
    fireEvent.click(screen.getByRole('button', { name: 'Brauzerda orqaga' }))
    expect(Object.fromEntries(where())).toEqual({ viloyat: '1703', tuman: '1703202' })
  })

  it('shows where a district sits, with links up that keep the product and the week', async () => {
    stubApi(api())
    renderAt('/hududlar?davr=2026-11-16&viloyat=1726&tuman=1726290')
    await districtTable()
    expect(screen.getByRole('link', { name: 'O‘zbekiston' }).getAttribute('href')).toBe('/hududlar?davr=2026-11-16')
    expect(screen.getByRole('link', { name: 'Toshkent shahri' }).getAttribute('href')).toBe('/hududlar?davr=2026-11-16&viloyat=1726')
    expect(screen.getByText('Yashnobod tumani', { selector: '[aria-current="page"]' })).toBeTruthy()
    fireEvent.click(screen.getByRole('link', { name: 'Toshkent shahri' }))
    expect(Object.fromEntries(where())).toEqual({ davr: '2026-11-16', viloyat: '1726' })
    expect(await screen.findByText('Toshkent shahri', { selector: '[aria-current="page"]' })).toBeTruthy()
  })

  it('opens a district from a link of another screen in its own region, and its case names that region', async () => {
    permissions.add('cases.create')
    stubApi(api())
    renderAt('/hududlar?tuman=1703206')
    const sheet = await screen.findByRole('article', { name: 'Shakar, Baliqchi' })
    expect(screen.getByRole('link', { name: 'Andijon viloyati' }).getAttribute('href')).toBe('/hududlar?viloyat=1703')
    // Both source rows of the change, from the stored files (25.11 line 4386, 18.11 line 4393).
    expect(await within(sheet).findByText('4386')).toBeTruthy()
    expect(await within(sheet).findByText('4393')).toBeTruthy()
    fireEvent.click(await within(sheet).findByRole('button', { name: 'Tekshiruv ochish' }))
    const dialog = await screen.findByRole('alertdialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tekshiruv ochish' }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].body).toMatchObject({
      title: 'Baliqchi · Shakar: mahalliy narx',
      region_id: 'andijon',
      entity_ids: ['narxstat:1703206'],
      market_id: 'district:andijon:1703206',
      period_start: '2026-11-16',
      period_end: '2026-11-23',
    })
  })

  it('leaves the republic a region chooser for a product the source publishes by district only', async () => {
    const calls = stubApi(api({ regions: () => unknownSeries }))
    renderAt('/hududlar')
    expect(await screen.findByText('Manba bu mahsulotni hududlar bo‘yicha emas, faqat tumanlar bo‘yicha e’lon qiladi: hududni tanlang.')).toBeTruthy()
    const table = screen.getByRole('table', { name: 'Shakar · hududni tanlang' })
    expect(within(table).getAllByRole('button')).toHaveLength(14)
    expect(screen.queryByText('Hudud qatorlari yuklanmadi')).toBeNull()
    fireEvent.click(within(table).getByRole('button', { name: 'Andijon' }))
    const districts = await districtTable('Andijon viloyati')
    // The region level asks for the region's own row too and takes the same 422 as an answer: no benchmark, no error.
    await waitFor(() => expect(calls.some((u) => u.pathname.endsWith('/observations/regions') && u.searchParams.has('period'))).toBe(true))
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)))
    expect(within(districts).queryByText(/hudud satri/)).toBeNull()
    expect(screen.queryByText(/yuklanmadi/)).toBeNull()
  })

  it('puts the region’s own row above its districts only when it shares their published unit', async () => {
    stubApi(api({ regions: (url) => ({ body: regionsResult({ period: url.searchParams.get('period'), published: true }) }) }))
    renderAt('/hududlar?viloyat=1726')
    const table = await districtTable()
    await waitFor(() => expect(within(table).getAllByRole('row')).toHaveLength(1 + 1 + 12))
    expect(plain(within(table).getAllByRole('row')[1].textContent)).toBe(
      'Toshkent shahri · hudud satri12 419 so‘m/kg▲ +83o‘sish, +83 so‘m/kg18.11.2026–',
    )
  })

  it('keeps a region row in another unit out of its districts’ table', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?viloyat=1726')
    const table = await districtTable()
    await waitFor(() => expect(calls.some((u) => u.pathname.endsWith('/observations/regions') && u.searchParams.get('period') === '2026-11-23')).toBe(true))
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)))
    expect(within(table).getAllByRole('row')).toHaveLength(1 + 12)
    expect(within(table).queryByText(/hudud satri/)).toBeNull()
  })

  it('says so when the region’s own row fails to load, keeping the districts’ values', async () => {
    const failure: Reply = {
      status: 500,
      body: { title: 'Internal Server Error', status: 500, detail: 'Snapshot o‘qilmadi.', code: 'internal_error' },
    }
    stubApi(api({ regions: () => failure }))
    renderAt('/hududlar?viloyat=1726')
    const table = await districtTable()
    expect(await screen.findByText(/^Toshkent shahri hudud qatori yuklanmadi: Snapshot o‘qilmadi\./)).toBeTruthy()
    // The districts' own values stay, without a benchmark row.
    expect(within(table).getAllByRole('row')).toHaveLength(1 + 12)
  })

  it('lists a district-level city without an OSM boundary in the table and says why it is not on the map', async () => {
    stubApi(api())
    renderAt('/hududlar?viloyat=1708')
    const table = await districtTable('Jizzax viloyati')
    expect(plain(rowOf(table, 'Jizzax sh.').textContent)).toMatch(/^Jizzax sh\.12 273 so‘m\/kg▼ −273/)
    expect(screen.getByText('Jizzax sh.: OpenStreetMapda chegarasi yo‘q, qiymati jadvalda.')).toBeTruthy()
  })

  it('shows the newest week, and says so, when the link names a week without region rows', async () => {
    stubApi(api())
    renderAt('/hududlar?davr=2026-10-05')
    await republicTable('23–29-noyabr 2026 haftasi')
    const notice = screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!
    expect(plain(notice.textContent)).toContain('5–11-oktabr 2026 haftasida bu mahsulotning hudud qatorlari yo‘q: 23–29-noyabr 2026 haftasi ko‘rsatilmoqda.')
  })

  it('switches regions without carrying the last region’s district or rows', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?viloyat=1703&tuman=1703206')
    expect(await screen.findByRole('article', { name: 'Shakar, Baliqchi' })).toBeTruthy()
    fireEvent.click(screen.getByRole('link', { name: 'O‘zbekiston' }))
    const republic = await republicTable('23–29-noyabr 2026 haftasi')
    fireEvent.click(within(republic).getByRole('button', { name: 'Jizzax' }))
    const table = await districtTable('Jizzax viloyati')
    expect(Object.fromEntries(where())).toEqual({ viloyat: '1708' })
    expect(within(table).queryByRole('button', { name: 'Baliqchi' })).toBeNull()
    expect(screen.queryByRole('article', { name: /Baliqchi/ })).toBeNull()
    const asked = calls.filter((u) => u.pathname.endsWith('/geographic-markets/observations')).map((u) => u.searchParams.get('region_id'))
    expect(new Set(asked)).toEqual(new Set(['andijon', 'jizzax']))
  })

  it('asks for the shown region only: never for a district’s region the link does not show, nor for an unknown one', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?davr=2026-13-45&viloyat=1706&tuman=1703202')
    // Buxoro has no sugar rows in these fixtures: its empty state still says what the link asked for.
    expect(await screen.findByText('Bu mahsulot Buxoro viloyati tumanlarida kuzatilmagan')).toBeTruthy()
    const notice = plain(screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!.textContent)
    expect(notice).toContain('Havoladagi «2026-13-45» sana emas.')
    expect(notice).toContain('«1703202» kodi Buxoro viloyati tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.')
    const asked = calls.filter((u) => u.pathname.endsWith('/geographic-markets/observations')).map((u) => u.searchParams.get('region_id'))
    expect(new Set(asked)).toEqual(new Set(['buxoro']))
    expect(screen.queryByRole('article')).toBeNull()
  })

  it('asks for no district rows for a region code no region has', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?viloyat=1799')
    await republicTable('23–29-noyabr 2026 haftasi')
    expect(plain(screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!.textContent)).toContain(
      '«1799» kodi hududlar ro‘yxatida yo‘q: respublika ko‘rsatilmoqda.',
    )
    expect(calls.some((u) => u.pathname.endsWith('/geographic-markets/observations'))).toBe(false)
  })

  it('reads only a 7-digit code as a district: a region code in `tuman` opens nothing', async () => {
    const calls = stubApi(api())
    renderAt('/hududlar?tuman=1703')
    await republicTable('23–29-noyabr 2026 haftasi')
    expect(plain(screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!.textContent)).toContain(
      'Havoladagi «1703» tuman kodi emas: hech qaysi tuman tanlanmagan.',
    )
    expect(calls.some((u) => u.pathname.endsWith('/geographic-markets/observations'))).toBe(false)
  })

  it('still says what the link asked for when the rows fail to load, and on the region chooser', async () => {
    stubApi(
      api({
        observations: () => ({ status: 500, body: { title: 'Internal Server Error', status: 500, detail: 'Xato.', code: 'internal_error' } }),
      }),
    )
    renderAt('/hududlar?davr=2026-13-45&viloyat=1726&tuman=1726999')
    expect(await screen.findByText('Tuman kuzatuvlari yuklanmadi')).toBeTruthy()
    const notice = plain(screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!.textContent)
    expect(notice).toContain('Havoladagi «2026-13-45» sana emas.')
    expect(notice).toContain('«1726999» kodi Toshkent shahri tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.')
  })

  it('says a rejected week on the chooser of a product published by district only', async () => {
    stubApi(api({ regions: () => unknownSeries }))
    renderAt('/hududlar?davr=2026-13-45')
    expect(await screen.findByText(/faqat tumanlar bo‘yicha e’lon qiladi/)).toBeTruthy()
    expect(plain(screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!.textContent)).toContain('Havoladagi «2026-13-45» sana emas.')
  })

  it('shows the republic for a region code that is not one, and says so', async () => {
    stubApi(api())
    renderAt('/hududlar?viloyat=andijon&tuman=1703202')
    await republicTable('23–29-noyabr 2026 haftasi')
    const notice = plain(screen.getByText('Havoladagi tanlov topilmadi').closest('[data-tone]')!.textContent)
    expect(notice).toContain('Havoladagi «andijon» hudud kodi emas: respublika ko‘rsatilmoqda.')
    expect(notice).toContain('«1703202» tumani ko‘rsatilmadi: havoladagi hudud topilmadi.')
  })
})
