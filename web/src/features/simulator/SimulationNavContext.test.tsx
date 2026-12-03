// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { formatDate } from '../../lib/format'
import { REC, SCENARIO_ID, SCENARIO_RUN, recorded, stubApi, verdict } from './fixtures.test-helpers'
import { dayToDate, RUN_STATUS_UZ } from './model'
import { FORMULA_TITLE, NAV_SIM_LABEL, navCalibration, navProgress } from './navContext'
import SimulationNavContext from './SimulationNavContext'

afterEach(() => vi.unstubAllGlobals())

function renderNav(path: string, collapsed = false) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <SimulationNavContext collapsed={collapsed} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const scenario = REC.scenarios.items.find((s) => s.id === SCENARIO_ID)!
const run = REC.runs.items.find((r) => r.id === SCENARIO_RUN)!
const period = `${formatDate(scenario.spec.start_date)} – ${formatDate(dayToDate(scenario.spec.start_date, run.horizon_days - 1))}`

describe('SimulationNavContext (directive 10 §04)', () => {
  it('names the simulation in words and shows the shown run’s id, status, period, calibration and scenario', async () => {
    stubApi()
    renderNav(`/simulyator/${SCENARIO_RUN}`)
    const group = screen.getByRole('group', { name: 'Simulyatsiya konteksti' })
    expect(screen.getByText(NAV_SIM_LABEL)).toBeTruthy()
    expect(await screen.findByText(period)).toBeTruthy()
    expect(group.textContent).toContain(`${SCENARIO_RUN.slice(0, 8)} · ${RUN_STATUS_UZ.succeeded}`)
    expect(screen.getByTitle(SCENARIO_RUN)).toBeTruthy()
    // The recorded run is on the active set, which a calibration produced: the set's name is in the full text.
    expect(screen.getByText('Kalibrlangan to‘plam').getAttribute('title')).toBe(`Kalibrlangan to‘plam: «${REC.parameters.name}» (faol)`)
    expect(screen.getByText(scenario.name).getAttribute('title')).toBe(scenario.name)
    expect(group.getAttribute('title')).toBeNull() // the lines are the text; the rail's tooltip text is for the collapsed form
    expect(screen.queryByRole('progressbar')).toBeNull()
  })

  it('shows the engine’s own day, replicate and progress while a run computes, and nothing it did not report', async () => {
    const running = {
      ...run,
      status: 'running',
      finished_at: null,
      progress: { stage: 'simulating', replicate: 3, replicates: 20, day: 42, horizon_days: run.horizon_days, fraction: 0.1123 },
    }
    stubApi((call) =>
      call.url.pathname.endsWith('/simulation/runs')
        ? { body: { ...REC.runs, items: REC.runs.items.map((r) => (r.id === SCENARIO_RUN ? running : r)) } }
        : recorded(call),
    )
    renderNav(`/simulyator/${SCENARIO_RUN}`)
    // The engine reports finished days (engine.py: t + 1): day 42 done means the last computed day is index 41.
    expect(await screen.findByText(`Sana: ${formatDate(dayToDate(scenario.spec.start_date, 41))}`)).toBeTruthy()
    expect((screen.getByRole('progressbar', { name: 'Hisob jarayoni' }) as HTMLProgressElement).value).toBeCloseTo(0.1123)
    expect(screen.getByText(/^11% · 3\/20 rep\.$/)).toBeTruthy()
    expect(screen.getByRole('group').textContent).toContain(RUN_STATUS_UZ.running)
    expect(screen.queryByText(period)).toBeNull()
  })

  it('ends the live date on the period’s last day when the engine reports the whole horizon', () => {
    const done = { ...run, status: 'running' as const, progress: { stage: 'simulating', day: run.horizon_days, horizon_days: run.horizon_days, fraction: 0.05 } }
    const p = navProgress(done, scenario.spec.start_date)!
    expect(p.date).toBe(dayToDate(scenario.spec.start_date, run.horizon_days - 1))
    expect(period.endsWith(formatDate(p.date))).toBe(true)
    expect(navProgress({ ...done, progress: { stage: 'running', fraction: 0 } }, scenario.spec.start_date)?.date).toBeNull()
    expect(navProgress(run, scenario.spec.start_date)).toBeNull()
  })

  it('names a calibration that no longer holds as such, never as the calibrated set (decision 13)', () => {
    const stale = 'Eskirgan kalibrlash: manba qatorlari joriy snapshotda o‘zgargan'
    const gone = 'Kalibrlash manbalari joriy snapshotda yo‘q: hisob kalibrlangan sifatida ko‘rsatilmaydi'
    const judged = (change: Parameters<typeof verdict>[1]) => ({ ...run, calibration_admissibility: verdict(run, change) })
    expect(navCalibration(judged({ status: 'stale', sources_admissible: false, label_uz: stale }), REC.parameters)).toEqual({ short: 'Eskirgan kalibrlash', full: stale })
    expect(navCalibration(judged({ status: 'inadmissible', sources_admissible: false, label_uz: gone }), REC.parameters)).toEqual({ short: 'Kalibrlash manbasi yo‘q', full: gone })
    expect(navCalibration(judged({}), REC.parameters).short).toBe('Kalibrlangan to‘plam')
  })

  it('finds the shown run in the terminal state’s run key too (directive 11)', async () => {
    stubApi()
    renderNav(`/simulyator?origin=simulated&run=${SCENARIO_RUN}`)
    expect(await screen.findByText(period)).toBeTruthy()
    expect(screen.getByTitle(SCENARIO_RUN)).toBeTruthy()
  })

  it('shows the label alone until the server answers', () => {
    stubApi()
    renderNav('/simulyator')
    const group = screen.getByRole('group', { name: 'Simulyatsiya konteksti' })
    expect(group.textContent).toBe(NAV_SIM_LABEL)
  })

  it('collapses to «SIM» with the whole context in words for the tooltip and assistive technology', async () => {
    stubApi()
    const { container } = renderNav(`/simulyator/${SCENARIO_RUN}`, true)
    const line = container.querySelector('p')!
    await waitFor(() => expect(line.getAttribute('title')).toContain(period))
    expect(line.querySelector('[aria-hidden="true"]')?.textContent).toBe('SIM')
    expect(screen.getByText(new RegExp(`^${NAV_SIM_LABEL}\\. Hisob ${SCENARIO_RUN}: ${RUN_STATUS_UZ.succeeded}\\.`))).toBeTruthy()
  })

  it('says the one-month page is the formula scenario, without reading runs', () => {
    const calls = stubApi()
    renderNav('/simulyator/bir-oylik')
    expect(screen.getByText(NAV_SIM_LABEL)).toBeTruthy()
    expect(screen.getByText(FORMULA_TITLE)).toBeTruthy()
    expect(calls).toEqual([])
  })

  it('renders nothing and requests nothing outside the simulator', async () => {
    const calls = stubApi()
    const { container } = renderNav('/monitoring')
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(container.innerHTML).toBe('')
    expect(calls).toEqual([])
  })

  it('tells the run’s parameters apart from the active set by the server’s ids', () => {
    const active = REC.parameters
    expect(navCalibration(run, active).short).toBe('Kalibrlangan to‘plam')
    expect(navCalibration(run, { ...active, id: 'another-set' }).short).toBe('Kalibrlangan (faol emas)')
    const uncalibrated = { ...run, summary: { ...run.summary, calibration_run_id: null } }
    expect(navCalibration(uncalibrated, active).short).toBe('Boshlang‘ich farazlar')
  })
})
