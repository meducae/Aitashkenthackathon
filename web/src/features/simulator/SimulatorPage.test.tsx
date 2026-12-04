// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { formatDate } from '../../lib/format'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { BASELINE_RUN, REC, SCENARIO_ID, SCENARIO_RUN, recorded, stubApi, verdict } from './fixtures.test-helpers'
import { periodsOf, tableOf } from './model'
import SimulatorPage from './SimulatorPage'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: ({
    title,
    series,
    unit,
    pointNoun = 'kuzatuv',
  }: {
    title: string
    series: { id: string; label: string; points: unknown[] }[]
    unit: string | null
    pointNoun?: string
  }) => (
    <figure aria-label={title} data-point-noun={pointNoun}>
      {series.map((s) => (
        <span key={s.id}>{`${s.label}: ${s.points.length} · ${unit ?? ''}`}</span>
      ))}
    </figure>
  ),
}))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  permissions.add('market.read')
  window.localStorage.clear()
})

const mascotIn = (el: ParentNode) => el.querySelector('[data-mascot-state]')?.getAttribute('data-mascot-state') ?? null
afterEach(() => vi.unstubAllGlobals())

/** A link that navigates inside the open page (the router keeps the page mounted). */
function Go({ to }: { to: string }) {
  const navigate = useNavigate()
  return (
    <button type="button" onClick={() => void navigate(to)}>
      Havolaga o‘tish
    </button>
  )
}

/** Where the router is: the path and query the page wrote. */
function Where() {
  const { pathname, search } = useLocation()
  return <output aria-label="Manzil">{pathname + search}</output>
}
const where = () => screen.getByRole('status', { name: 'Manzil' }).textContent ?? ''

function renderPage(path = `/simulyator/${SCENARIO_RUN}`, go?: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        {go && <Go to={go} />}
        <Where />
        <Routes>
          <Route path="/simulyator" element={<SimulatorPage />} />
          <Route path="/simulyator/:runId" element={<SimulatorPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const scenarioName = REC.scenarios.items.find((s) => s.id === SCENARIO_ID)!.name
const days = periodsOf(tableOf(REC.resultsDayScenario, 'price_paths'), 'shakar')
const weeks = periodsOf(tableOf(REC.resultsWeekScenario, 'price_paths'), 'shakar')

describe('SimulatorPage (recorded calibrated run)', () => {
  it('plays back the stored weeks first and loads the day tables only when «Kunlik» is picked (§17)', async () => {
    const calls = stubApi()
    renderPage()
    expect(await screen.findByRole('heading', { level: 2, name: scenarioName })).toBeTruthy()
    let transport = await screen.findByRole('group', { name: 'Hisoblangan holatlarni ijro etish' })
    expect(within(transport).getByText(formatDate(weeks[0]))).toBeTruthy()
    fireEvent.click(within(transport).getByRole('button', { name: 'Keyingi hafta' }))
    expect(within(transport).getByText(formatDate(weeks[1]))).toBeTruthy()
    const isDay = (c: (typeof calls)[number]) => c.url.searchParams.get('freq') === 'day' || (c.body as { freq?: string } | null)?.freq === 'day'
    expect(calls.filter(isDay)).toEqual([])

    fireEvent.click(screen.getByRole('radio', { name: 'Kunlik' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Keyingi kun' })).toBeTruthy())
    transport = screen.getByRole('group', { name: 'Hisoblangan holatlarni ijro etish' })
    expect(within(transport).getByText(formatDate(days[0]))).toBeTruthy()
    fireEvent.click(within(transport).getByRole('button', { name: 'Keyingi kun' }))
    expect(within(transport).getByText(formatDate(days[1]))).toBeTruthy()
    // The slider moves through the stored periods: its last position is the last stored day, not an invented one.
    const slider = within(transport).getByRole('slider')
    fireEvent.change(slider, { target: { value: String(days.length - 1) } })
    expect(within(transport).getByText(formatDate(days.at(-1)!))).toBeTruthy()
    expect(calls.filter(isDay).map((c) => c.url.pathname.split('/').at(-1))).toEqual(expect.arrayContaining(['results', 'compare']))
    expect(screen.getAllByText('Simulyatsiya natijasi — kuzatuv emas').length).toBeGreaterThan(0)

    // Mezon guides the editor and a run's wait, never the charts of a finished run.
    expect(mascotIn(document)).toBeNull()
    // The signed difference takes the market's up or down colour by its sign.
    const natija = screen.getByRole('region', { name: 'Natija' })
    const signedValue = within(natija).getAllByText(/^[+−-]?\d/).find((el) => el.hasAttribute('data-direction'))
    expect(signedValue?.getAttribute('data-direction')).toMatch(/^(up|down)$/)
    // The workspace shell owns <main>: the run is a region named by its title.
    expect(screen.queryByRole('main')).toBeNull()
    expect(screen.getByRole('region', { name: scenarioName })).toBeTruthy()
    // Each run in the rail says its horizon, replicates and parameter origin in one line.
    const list = screen.getByRole('list', { name: 'Simulyatsiya hisoblari' })
    expect(within(list).getAllByText(/^\d+ kun · \d+ replikatsiya · (kalibrlangan|farazlar)$/).length).toBeGreaterThan(0)
    // The bench opens on observed against simulated; its market response adds the paired difference and the drivers,
    // and the price paths are the playback's alone.
    expect(screen.getByRole('tab', { name: 'Kuzatilgan va hisoblangan' }).getAttribute('aria-selected')).toBe('true')
    fireEvent.click(screen.getByRole('tab', { name: 'Bozor javobi' }))
    const response = screen.getByRole('tabpanel')
    expect(await within(response).findByText('Ssenariy − bazaviy narx farqi')).toBeTruthy()
    expect(within(response).queryByText(/narx yo‘li/i)).toBeNull()
  })

  it('shows calibration with observed sources, consumer impact and the agent inspector with its notes', async () => {
    stubApi()
    renderPage()
    await screen.findByRole('heading', { level: 2, name: scenarioName })

    fireEvent.click(await screen.findByRole('tab', { name: 'Kalibrlash' }))
    const targets = await screen.findByRole('table', { name: 'Kalibrlash maqsadlari: kuzatilgan manba bilan' })
    // The exchange target is insufficient on the open-window snapshot (README decision 13) and says why.
    const exchange = within(targets).getByText('Birjadagi kunlik o‘zgarishlar').closest('tr')!
    expect(within(exchange).getAllByText(/Yetarli emas|oynada yo‘q/).length).toBeGreaterThan(0)
    expect(within(targets).getAllByText('siat_3780').length).toBeGreaterThan(0)
    expect(screen.queryByText('Mos emas')).toBeNull()

    fireEvent.click(screen.getByRole('tab', { name: 'Iste’molchiga ta’sir' }))
    expect(await within(screen.getByRole('tabpanel')).findByText('Qat’iy savat farqi (jami)')).toBeTruthy()
    // The headline strip shows the same server figure, on the simulation surface.
    const result = screen.getByRole('region', { name: 'Natija' })
    expect(result.hasAttribute('data-simulated')).toBe(true)
    expect(await within(result).findByText('Qat’iy savat farqi (jami)')).toBeTruthy()

    // The inspector opens on demand in a drawer.
    fireEvent.click(screen.getByRole('button', { name: 'Inspektor' }))
    const inspector = await screen.findByRole('dialog', { name: /Inspektor/ })
    // The drawer's title names it; the inspector adds no heading of its own.
    expect(within(inspector).queryByRole('heading', { name: 'Inspektor' })).toBeNull()
    fireEvent.click(within(inspector).getByRole('radio', { name: 'Agent' }))
    for (const note of REC.agents.notes_uz) expect(await within(inspector).findByText(note)).toBeTruthy()
    expect(within(inspector).getByText('Agent xususiyatlari qayerdan olingan')).toBeTruthy()
  })

  it('hides the editor without simulation.run and says which permission is needed', async () => {
    stubApi()
    renderPage()
    await screen.findByRole('heading', { level: 2, name: scenarioName })
    expect(screen.queryByRole('form', { name: 'Ssenariy muharriri' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Ssenariy muharriri' })).toBeNull()
    expect(screen.getByText(/simulation\.run ruxsati kerak/)).toBeTruthy()
  })

  it('opens the editor prefilled from the one-month scenario, with the mapping named as approximate', async () => {
    permissions.add('simulation.run')
    const calls = stubApi()
    renderPage('/simulyator?oldindan=bir-oylik&fx=10&mahalliy=5')
    // The link opens the editor's drawer by itself.
    const drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    expect(await within(drawer).findByText('Bir oylik ssenariydan: taxminiy moslik')).toBeTruthy()
    const form = await within(drawer).findByRole('form', { name: 'Ssenariy muharriri' })
    expect((within(form).getByRole('textbox', { name: /Ssenariy nomi/ }) as HTMLInputElement).value).toContain('taxminiy moslik')
    fireEvent.click(within(form).getByRole('button', { name: 'Tekshirish va saqlash' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url.pathname.endsWith('/simulation/scenarios'))).toBe(true))
    const posted = calls.find((c) => c.method === 'POST' && c.url.pathname.endsWith('/simulation/scenarios'))!.body as {
      products: string[]
      shocks: { target: string; unit: string; value: number; product_keys: string[] }[]
    }
    expect(posted.products).toEqual(['shakar'])
    expect(posted.shocks.map((s) => [s.target, s.unit, s.value, s.product_keys])).toEqual([
      ['usd_uzs', 'percent_change', 10, []],
      ['wholesale_price', 'percent_change', 5, ['shakar']],
      ['fuel_transport', 'percent_change', 5, []],
    ])
  })

  it('saves a scenario through the server and shows its validation errors instead of a run button', async () => {
    permissions.add('simulation.run')
    const calls = stubApi()
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Ssenariy muharriri' }))
    const drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    // The simulation guide: Mezon beside the first-use hint, idle while the analyst edits.
    const guide = within(drawer).getByRole('region', { name: 'Ssenariy qanday ishlaydi' })
    expect(mascotIn(guide)).toBe('idle')
    const form = await screen.findByRole('form', { name: 'Ssenariy muharriri' })
    fireEvent.click(within(form).getByRole('button', { name: 'Tekshirish va saqlash' }))
    const issue = REC.scenarioInvalid.validation!.issues[0]
    expect(await within(form).findByText(issue.message_uz)).toBeTruthy()
    // The server rejected the scenario: Mezon warns.
    expect(mascotIn(guide)).toBe('warning')
    expect(within(form).queryByRole('button', { name: 'Ishga tushirish' })).toBeNull()
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url.pathname.endsWith('/simulation/scenarios'))).toBe(true))
    const posted = calls.find((c) => c.method === 'POST' && c.url.pathname.endsWith('/simulation/scenarios'))!.body as { products: string[] }
    expect(posted.products).toEqual(['shakar'])
  })

  it('reads a matched baseline by id when it is older than the listed page, instead of calling the run baseline-free', async () => {
    const withoutBaseline = { ...REC.runs, items: REC.runs.items.filter((r) => r.id !== BASELINE_RUN) }
    const calls = stubApi((call) =>
      call.method === 'GET' && call.url.pathname.endsWith('/simulation/runs') ? { body: withoutBaseline } : recorded(call),
    )
    renderPage()
    await screen.findByRole('heading', { level: 2, name: scenarioName })
    await waitFor(() => expect(calls.some((c) => c.url.pathname.endsWith(`/simulation/runs/${BASELINE_RUN}`))).toBe(true))
    await waitFor(() =>
      expect(calls.some((c) => c.url.pathname.endsWith('/simulation/compare') && (c.body as { baseline_run_id: string }).baseline_run_id === BASELINE_RUN)).toBe(true),
    )
    expect(screen.getByText('Juftlangan (bir xil tasodifiy sonlar)')).toBeTruthy()
  })

  it('shows the scenario’s own results when its baseline failed, and says why the paired figures are missing', async () => {
    const failed = { ...REC.runs, items: REC.runs.items.map((r) => (r.id === BASELINE_RUN ? { ...r, status: 'failed' as const } : r)) }
    const calls = stubApi((call) => (call.method === 'GET' && call.url.pathname.endsWith('/simulation/runs') ? { body: failed } : recorded(call)))
    renderPage()
    expect(await screen.findByRole('group', { name: 'Hisoblangan holatlarni ijro etish' })).toBeTruthy()
    expect(screen.getByText('Bazaviy hisob xato bilan tugadi: farq va iste’molchiga ta’sir hisoblanmaydi.')).toBeTruthy()
    expect(screen.getByText('Juftlangan · xato')).toBeTruthy()
    expect(screen.queryByRole('region', { name: 'Natija' })).toBeNull()
    expect(screen.queryByText(/Hisoblanmoqda/)).toBeNull()
    // Nothing paired is asked for: no difference, no consumer impact, no baseline results.
    const paired = (c: (typeof calls)[number]) =>
      c.url.pathname.endsWith('/simulation/compare') || c.url.pathname.endsWith('/consumer-impact') || c.url.pathname.includes(`/runs/${BASELINE_RUN}/`)
    expect(calls.filter(paired)).toEqual([])
  })

  it('opens the editor only on request, starts it blank when the run’s scenario is not listed, and keeps the draft when closed', async () => {
    permissions.add('simulation.run')
    const unlisted = { ...REC.scenarios, items: REC.scenarios.items.filter((s) => s.id !== SCENARIO_ID) }
    stubApi((call) => (call.method === 'GET' && call.url.pathname.endsWith('/simulation/scenarios') ? { body: unlisted } : recorded(call)))
    renderPage()
    await screen.findByRole('group', { name: 'Hisoblangan holatlarni ijro etish' })
    expect(screen.queryByRole('dialog')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Ssenariy muharriri' }))
    let drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    const name = within(drawer).getByRole('textbox', { name: /Ssenariy nomi/ }) as HTMLInputElement
    expect(name.value).toBe('Yangi ssenariy')
    fireEvent.change(name, { target: { value: 'Qoralama ssenariy' } })

    fireEvent.click(within(drawer).getByRole('button', { name: /yopish$/i }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    fireEvent.click(screen.getByRole('button', { name: 'Ssenariy muharriri' }))
    drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    expect((within(drawer).getByRole('textbox', { name: /Ssenariy nomi/ }) as HTMLInputElement).value).toBe('Qoralama ssenariy')
  })

  it('starts a run from the editor, closes the drawer and opens the new run', async () => {
    permissions.add('simulation.run')
    const valid = REC.scenarios.items.find((s) => s.id === SCENARIO_ID)!
    const other = REC.runs.items.find((r) => r.role === 'scenario' && r.scenario_id !== SCENARIO_ID)!
    const otherName = REC.scenarios.items.find((s) => s.id === other.scenario_id)!.name
    const calls = stubApi((call) => {
      const p = call.url.pathname
      if (call.method === 'POST' && p.endsWith('/simulation/scenarios')) return { status: 201, body: valid }
      if (call.method === 'POST' && p.endsWith('/simulation/runs')) return { status: 202, body: { job_id: 'job-test' } }
      if (call.method === 'GET' && p.endsWith('/simulation/runs') && call.url.searchParams.get('job_id') === 'job-test') {
        return { body: { ...REC.runs, items: [other], total: 1 } }
      }
      return recorded(call)
    })
    renderPage()
    // Each step is a request and a render; on a loaded machine one can outlast the default second.
    const slow = { timeout: 8000 }
    fireEvent.click(await screen.findByRole('button', { name: 'Ssenariy muharriri' }, slow))
    const drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' }, slow)
    fireEvent.click(within(drawer).getByRole('button', { name: 'Tekshirish va saqlash' }))
    fireEvent.click(await within(drawer).findByRole('button', { name: 'Ishga tushirish' }, slow))
    expect(await screen.findByRole('heading', { level: 2, name: otherName }, slow)).toBeTruthy()
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull(), slow)
    const started = calls.find((c) => c.method === 'POST' && c.url.pathname.endsWith('/simulation/runs'))
    expect((started?.body as { scenario_id: string } | undefined)?.scenario_id).toBe(valid.id)
  }, 40_000)

  it('opens the editor when a one-month link arrives while the page is open', async () => {
    permissions.add('simulation.run')
    stubApi()
    renderPage(`/simulyator/${SCENARIO_RUN}`, '/simulyator?oldindan=bir-oylik&fx=10&mahalliy=5')
    await screen.findByRole('group', { name: 'Hisoblangan holatlarni ijro etish' })
    expect(screen.queryByRole('dialog')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Havolaga o‘tish' }))
    const drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    expect(within(drawer).getByText('Bir oylik ssenariydan: taxminiy moslik')).toBeTruthy()
  })

  it('shows a run whose calibration no longer holds with the server’s verdict, never as calibrated (decision 13)', async () => {
    const label = 'Eskirgan kalibrlash: manba qatorlari joriy snapshotda o‘zgargan'
    const reason = 'Narx darajasi: oynadagi qatorlar soni o‘zgargan'
    const judge = (r: (typeof REC.runs.items)[number]) => {
      const v = r.calibration_admissibility
      if (!v || (r.id !== SCENARIO_RUN && r.id !== BASELINE_RUN)) return r
      const problem = { calibration_run_id: v.calibration_run_id, target: 'price_level', dataset_id: 'sugar', window_start: '2026-09-01', window_end: '2026-10-31', status: 'changed' as const, rows_then: 40, rows_now: 38, reason_uz: reason }
      return { ...r, calibration_admissibility: verdict(r, { status: 'stale', sources_admissible: false, label_uz: label, problems: [problem] }) }
    }
    stubApi((call) => {
      const answer = recorded(call)
      if (!answer || call.method !== 'GET' || !/\/simulation\/runs(\/[^/]+)?$/.test(call.url.pathname)) return answer
      const body = answer.body as typeof REC.runs | (typeof REC.runs.items)[number]
      return { body: 'items' in body ? { ...body, items: body.items.map(judge) } : judge(body) }
    })
    renderPage()
    // The notice and the bench's verdict line both say it.
    expect((await screen.findAllByText(label)).length).toBeGreaterThan(0)
    expect(screen.getByText(reason)).toBeTruthy()
    expect(screen.getByText('Kalibrlangan to‘plam · eskirgan')).toBeTruthy()
    const list = screen.getByRole('list', { name: 'Simulyatsiya hisoblari' })
    const current = within(list).getAllByRole('button').find((b) => b.getAttribute('aria-current') === 'true')!
    expect(current.textContent).toMatch(/replikatsiya · eskirgan kalibrlash$/)
  })

  it('remembers a dismissed guide on this device', async () => {
    permissions.add('simulation.run')
    stubApi()
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Ssenariy muharriri' }))
    let drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    fireEvent.click(within(drawer).getByRole('button', { name: 'Tushunarli' }))
    expect(within(drawer).queryByRole('region', { name: 'Ssenariy qanday ishlaydi' })).toBeNull()
    fireEvent.click(within(drawer).getByRole('button', { name: /yopish$/i }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    fireEvent.click(screen.getByRole('button', { name: 'Ssenariy muharriri' }))
    drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    expect(within(drawer).queryByRole('region', { name: 'Ssenariy qanday ishlaydi' })).toBeNull()
    expect(mascotIn(drawer)).toBeNull()
  })

  it('shows Mezon presenting beside a running run’s progress, and no results yet', async () => {
    permissions.add('simulation.run')
    const running = {
      ...REC.runs,
      items: REC.runs.items.map((r) =>
        r.id === SCENARIO_RUN ? { ...r, status: 'running' as const, progress: { stage: 'simulating', replicate: 3, replicates: 20, day: 40, horizon_days: 365, fraction: 0.4 } } : r,
      ),
    }
    stubApi((call) => (call.method === 'GET' && call.url.pathname.endsWith('/simulation/runs') ? { body: running } : recorded(call)))
    renderPage()
    const line = await screen.findByText(/Hisoblanmoqda: ssenariy va bazaviy hisob/)
    const status = line.closest('[role="status"]') as HTMLElement
    expect(within(status).getByRole('progressbar', { name: 'Hisob jarayoni' })).toBeTruthy()
    expect(mascotIn(status)).toBe('presenting')
    expect(screen.queryByRole('group', { name: 'Hisoblangan holatlarni ijro etish' })).toBeNull()
    // One Mezon at a time: while the editor drawer is open, its guide has it.
    fireEvent.click(screen.getByRole('button', { name: 'Ssenariy muharriri' }))
    const drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    expect(mascotIn(drawer)).toBe('idle')
    expect(mascotIn(status)).toBeNull()
    fireEvent.click(within(drawer).getByRole('button', { name: /yopish$/i }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(mascotIn(status)).toBe('presenting')
  })

  it('thinks while the server checks the scenario, then warns on its rejection', async () => {
    permissions.add('simulation.run')
    stubApi()
    const served = globalThis.fetch
    let release = () => {}
    const held = new Promise<void>((resolve) => {
      release = resolve
    })
    vi.stubGlobal('fetch', async (input: string | URL | Request, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
      const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()
      if (method === 'POST' && url.includes('/simulation/scenarios')) await held
      return served(input, init)
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Ssenariy muharriri' }))
    const drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    const guide = within(drawer).getByRole('region', { name: 'Ssenariy qanday ishlaydi' })
    const form = await screen.findByRole('form', { name: 'Ssenariy muharriri' })
    fireEvent.click(within(form).getByRole('button', { name: 'Tekshirish va saqlash' }))
    await waitFor(() => expect(mascotIn(guide)).toBe('thinking'))
    release()
    expect(await within(form).findByText(REC.scenarioInvalid.validation!.issues[0].message_uz)).toBeTruthy()
    expect(mascotIn(guide)).toBe('warning')
    // Closed and opened again, the editor starts afresh: no stale warning.
    fireEvent.click(within(drawer).getByRole('button', { name: /yopish$/i }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    fireEvent.click(screen.getByRole('button', { name: 'Ssenariy muharriri' }))
    const again = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
    expect(mascotIn(within(again).getByRole('region', { name: 'Ssenariy qanday ishlaydi' }))).toBe('idle')
  })

  it('keeps the guide working when the browser refuses storage', async () => {
    permissions.add('simulation.run')
    stubApi()
    const refuse = () => {
      throw new DOMException('blocked', 'SecurityError')
    }
    const get = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(refuse)
    const set = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(refuse)
    try {
      renderPage()
      fireEvent.click(await screen.findByRole('button', { name: 'Ssenariy muharriri' }))
      const drawer = await screen.findByRole('dialog', { name: 'Ssenariy muharriri' })
      const guide = within(drawer).getByRole('region', { name: 'Ssenariy qanday ishlaydi' })
      fireEvent.click(within(guide).getByRole('button', { name: 'Tushunarli' }))
      expect(within(drawer).queryByRole('region', { name: 'Ssenariy qanday ishlaydi' })).toBeNull()
    } finally {
      get.mockRestore()
      set.mockRestore()
    }
  })

  it('reads the shown run from the terminal state and rewrites a /simulyator/:runId link to it once (decision 62)', async () => {
    stubApi()
    renderPage(`/simulyator/${SCENARIO_RUN}?product_key=shakar`)
    expect(await screen.findByRole('region', { name: scenarioName })).toBeTruthy()
    await waitFor(() => expect(where()).toBe(`/simulyator?product_key=shakar&run=${SCENARIO_RUN}`))
  })

  it('opens the run in ?run= and writes a selection as run and origin=simulated, keeping the other keys', async () => {
    stubApi()
    renderPage(`/simulyator?region=1726&run=${SCENARIO_RUN}`)
    expect(await screen.findByRole('region', { name: scenarioName })).toBeTruthy()
    const list = screen.getByRole('list', { name: 'Simulyatsiya hisoblari' })
    const other = within(list).getAllByRole('button').find((b) => b.getAttribute('aria-current') !== 'true' && /replikatsiya/.test(b.textContent ?? ''))!
    fireEvent.click(other)
    await waitFor(() => expect(where()).toMatch(/^\/simulyator\?region=1726&origin=simulated&run=[\w-]+$/))
    expect(where()).not.toContain(SCENARIO_RUN)
  })

  it('says when the link asks for another data origin, substitutes nothing and offers the simulated one', async () => {
    stubApi()
    renderPage(`/simulyator?origin=observed&run=${SCENARIO_RUN}`)
    const title = await screen.findByText('Havoladagi manba — kuzatilgan bozor: bu rejim faqat simulyatsiyani ko‘rsatadi')
    expect(where()).toContain('origin=observed')
    fireEvent.click(screen.getByRole('button', { name: 'Simulyatsiyani tanlash' }))
    await waitFor(() => expect(where()).toContain('origin=simulated'))
    expect(title.isConnected).toBe(false)
  })

  it('shows observed against simulated as two charts under the calibration verdict, and says when no observed series is named', async () => {
    stubApi()
    renderPage()
    fireEvent.click(await screen.findByRole('tab', { name: 'Kuzatilgan va hisoblangan' }))
    const panel = screen.getByRole('tabpanel')
    expect(within(panel).getByText(/Kalibrlash manbalari joriy snapshotda o‘zgarmagan/)).toBeTruthy()
    expect(within(panel).getByText('Kuzatilgan narx qatori yo‘q')).toBeTruthy()
    const sim = await within(panel).findByRole('figure', { name: 'Simulyatsiya: shakar · bazaviy va ssenariy (o‘rtacha, ssenariy oralig‘i 2,5–97,5%)' })
    // Its summary counts simulated periods, never «kuzatuv».
    expect(sim.getAttribute('data-point-noun')).toBe('davr (simulyatsiya)')
    expect(sim.textContent).toContain(`Ssenariy: ${weeks.length}`)
    expect(sim.textContent).toContain('Bazaviy:')
    expect(sim.textContent).toContain('Oraliq 2,5%:')
    expect(sim.textContent).toContain('Oraliq 97,5%:')
  })

  it('draws the observed monthly series its calibration read, on its own chart', async () => {
    const level = { name: 'price_level:sugar~62e875a1', dataset_ids: ['siat_3780'] }
    const series = {
      kind: 'observations.series',
      context: { dataset_id: 'siat_3780', dataset_label: 'stat.uz SIAT' },
      tables: [
        {
          name: 'series',
          title_uz: 'Shakar · Shakar: O‘rtacha bozor narxi',
          columns: [
            { name: 'period', type: 'date', role: 'dimension', label_uz: 'Davr', unit: null },
            { name: 'value', type: 'decimal', role: 'measure', label_uz: 'O‘rtacha bozor narxi', unit: 'so‘m/t' },
          ],
          rows: [
            ['2026-09-01', '12909000'],
            ['2026-10-01', '12211000'],
          ],
          row_count: 2,
          truncated: false,
        },
      ],
      facts: [],
    }
    const calls = stubApi((call) => {
      if (call.url.pathname.endsWith('/observations/series')) return { body: series }
      const answer = recorded(call)
      if (!answer || !call.url.pathname.endsWith('/calibration/runs')) return answer
      const page = answer.body as typeof REC.calibrations
      // The server keeps price-level targets under targets.levels (calibration/service.py).
      const items = page.items.map((c, i) => (i === 0 ? { ...c, targets: { ...c.targets, levels: [level] } } : c))
      return { body: { ...page, items } }
    })
    renderPage()
    fireEvent.click(await screen.findByRole('tab', { name: 'Kuzatilgan va hisoblangan' }))
    // titled by the series' own Uzbek name from the server, never the raw product key
    const observed = await screen.findByRole('figure', { name: 'Kuzatilgan: Shakar · Shakar: O‘rtacha bozor narxi · oylik' })
    expect(observed.getAttribute('data-point-noun')).toBe('kuzatuv')
    expect(observed.textContent).toContain('Kuzatilgan narx: 2 · so‘m/t')
    const q = calls.find((c) => c.url.pathname.endsWith('/observations/series'))!.url.searchParams
    expect([q.get('dataset_id'), q.get('product_key'), q.get('price_type'), q.get('freq')]).toEqual(['siat_3780', 'sugar~62e875a1', 'average_market', 'month'])
  })

  it('opens on the calibrated showcase when the link names no run, even when a newer run exists', async () => {
    const showcase = REC.runs.items.filter((r) => r.id === SCENARIO_RUN || r.id === BASELINE_RUN)
    const newerFirst = { ...REC.runs, items: [...REC.runs.items.filter((r) => !showcase.includes(r)), ...showcase] }
    stubApi((call) => {
      const answer = recorded(call)
      if (!answer || call.method !== 'GET' || !call.url.pathname.endsWith('/simulation/runs') || call.url.searchParams.get('calibrated') === 'true') return answer
      const page = answer.body as typeof REC.runs
      const order = newerFirst.items.map((r) => r.id)
      return { body: { ...page, items: [...page.items].sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id)) } }
    })
    renderPage('/simulyator')
    expect(await screen.findByRole('region', { name: scenarioName })).toBeTruthy()
  })

  it('labels a detector evaluation\'s synthetic runs «sintetik», in the list and on the run (PRODUCT.md)', async () => {
    stubApi()
    renderPage('/simulyator?run=01a236c9-2cc7-710f-a50c-73e5ff7d8943')
    // On the run: beside its title and status.
    const badge = await screen.findByText('Sintetik')
    expect(badge.closest('header')?.querySelector('#sim-run-title')).not.toBeNull()
    const list = screen.getByRole('list', { name: 'Simulyatsiya hisoblari' })
    // the list shows the evaluation run in view (the others behind its switch), labelled in full
    expect(within(list).getAllByText('Sintetik baholash').length).toBeGreaterThan(0)
    expect(within(list).queryByText('Baholash')).toBeNull()
  })

  it('opens on the detector evaluations when the link asks for that tab', async () => {
    stubApi()
    renderPage('/simulyator?run=01a236c9-2cc7-710f-a50c-73e5ff7d8943&tab=detectors')
    const tab = await screen.findByRole('tab', { name: 'Detektor baholash' })
    expect(tab.getAttribute('aria-selected')).toBe('true')
    expect(await within(screen.getByRole('tabpanel')).findByRole('table')).toBeTruthy()
  })

  it('opens the lab without a run on the one-month path where that page is not routed, never «?run=bir-oylik»', async () => {
    stubApi()
    renderPage('/simulyator/bir-oylik?product_key=shakar')
    expect(await screen.findByRole('region', { name: scenarioName })).toBeTruthy()
    await waitFor(() => expect(where()).toBe('/simulyator?product_key=shakar'))
    expect(screen.queryByText('Havoladagi hisob ro‘yxatda topilmadi')).toBeNull()
  })

  it('says so when the run in the link is not listed', async () => {
    stubApi()
    renderPage('/simulyator/01a00000-0000-7000-8000-000000000000')
    expect(await screen.findByText('Havoladagi hisob ro‘yxatda topilmadi')).toBeTruthy()
  })
})
