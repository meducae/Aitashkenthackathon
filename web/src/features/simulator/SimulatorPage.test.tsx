// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { formatDate } from '../../lib/format'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { BASELINE_RUN, REC, SCENARIO_ID, SCENARIO_RUN, recorded, stubApi } from './fixtures.test-helpers'
import { periodsOf, tableOf } from './model'
import SimulatorPage from './SimulatorPage'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  permissions.add('market.read')
})
afterEach(() => vi.unstubAllGlobals())

function renderPage(path = `/simulyator/${SCENARIO_RUN}`) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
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
    expect(await screen.findByText('Qat’iy savat farqi (jami)')).toBeTruthy()

    const inspector = screen.getByRole('region', { name: 'Inspektor' })
    fireEvent.click(within(inspector).getByRole('radio', { name: 'Agent' }))
    for (const note of REC.agents.notes_uz) expect(await within(inspector).findByText(note)).toBeTruthy()
    expect(within(inspector).getByText('Agent xususiyatlari qayerdan olingan')).toBeTruthy()
  })

  it('hides the editor without simulation.run and says which permission is needed', async () => {
    stubApi()
    renderPage()
    await screen.findByRole('heading', { level: 2, name: scenarioName })
    expect(screen.queryByRole('form', { name: 'Ssenariy muharriri' })).toBeNull()
    expect(screen.getByText(/simulation\.run ruxsati kerak/)).toBeTruthy()
  })

  it('opens the editor prefilled from the one-month scenario, with the mapping named as approximate', async () => {
    permissions.add('simulation.run')
    const calls = stubApi()
    renderPage('/simulyator?oldindan=bir-oylik&fx=10&mahalliy=5')
    expect(await screen.findByText('Bir oylik ssenariydan: taxminiy moslik')).toBeTruthy()
    const form = await screen.findByRole('form', { name: 'Ssenariy muharriri' })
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
    const form = await screen.findByRole('form', { name: 'Ssenariy muharriri' })
    fireEvent.click(within(form).getByRole('button', { name: 'Tekshirish va saqlash' }))
    const issue = REC.scenarioInvalid.validation!.issues[0]
    expect(await within(form).findByText(issue.message_uz)).toBeTruthy()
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

  it('says so when the run in the link is not listed', async () => {
    stubApi()
    renderPage('/simulyator/01a00000-0000-7000-8000-000000000000')
    expect(await screen.findByText('Havoladagi hisob ro‘yxatda topilmadi')).toBeTruthy()
  })
})
