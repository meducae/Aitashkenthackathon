// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { formatNumber } from '../../lib/format'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { CALIBRATION_ID, REC, SCENARIO_RUN, recorded, stubApi } from './fixtures.test-helpers'
import { columnOf, factOf, formatCell, isEvaluationRun, numOf, periodsOf, rowAt, SIM_LABEL, tableOf } from './model'
import { SimulationPanel } from './SimulationPanel'

vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
afterEach(() => vi.unstubAllGlobals())

function renderPanel(canRun = false) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <SimulationPanel canRun={canRun} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('SimulationPanel (recorded calibrated sugar-market run)', () => {
  it('shows the run with its label, chain, consumer impact and calibration targets with sources', async () => {
    const calls = stubApi()
    renderPanel()
    const panel = await screen.findByRole('region', { name: 'Bozor simulyatsiyasi' })
    expect(within(panel).getByText(SIM_LABEL)).toBeTruthy()

    // The runs are read after the active set (GET /simulation/parameters), pages of 20 until a pair on it appears.
    const runsCall = await waitFor(() => {
      const call = calls.find((c) => c.url.pathname.endsWith('/simulation/runs'))
      if (!call) throw new Error('no runs request yet')
      return call
    })
    expect(runsCall.url.searchParams.get('calibrated')).toBe('true')
    expect(runsCall.url.searchParams.get('evaluation')).toBe('false')
    expect(runsCall.url.searchParams.get('limit')).toBe('20')
    expect(runsCall.url.searchParams.get('product_key')).toBe('shakar')
    expect(runsCall.url.searchParams.get('status')).toBe('succeeded')

    // Final-period difference: the compare service's fact, as recorded.
    const diff = factOf(REC.compareWeek, 'final_period_diff_pct')!
    expect(await within(panel).findByText(new RegExp(`\\+${formatNumber(diff.value as number, 2)}%`))).toBeTruthy()

    // The chain at the last stored week: the wholesale index of both runs, from chain_paths.
    const chain = tableOf(REC.resultsWeekScenario, 'chain_paths')!
    const last = periodsOf(chain, 'shakar').at(-1)!
    const list = await within(panel).findByRole('list', { name: /Narx tarqalishi/ })
    const wholesale = within(list).getByText(/ulgurji indeks/).closest('li')!
    const sValue = formatCell(numOf(chain, rowAt(chain, last, 'shakar')!, 'wholesale_index'), columnOf(chain, 'wholesale_index'))
    expect(within(wholesale).getByText(sValue)).toBeTruthy()
    expect(within(list).getByText('Xarajat qatlami, agent emas')).toBeTruthy()

    // Consumer impact facts with their intervals.
    const basket = factOf(REC.impactTotal, 'fixed_basket_diff')!
    expect(await within(panel).findByText(basket.label_uz)).toBeTruthy()
    expect(within(panel).getByText(basket.note!)).toBeTruthy()
    // The server writes the interval in Uzbek number format (ebdb5c8): no decimal point beside "2,08%".
    expect(basket.note).toMatch(/^20 replikatsiya oralig‘i: [0-9 ]+ … [0-9 ]+$/)
    expect(within(panel).getByText('20 replikatsiya oralig‘i: 494,54 … 593,39')).toBeTruthy()

    // Calibration targets with their observed sources; an insufficient target says why (the exchange range has no
    // rows outside the open uzex.uz window, README decision 13); no estimate failed its check in this run.
    const targets = await within(panel).findByRole('list', { name: /Kalibrlash maqsadlari/ })
    expect(within(targets).getByText('Oylik narx o‘sishi')).toBeTruthy()
    expect(within(targets).getAllByText('siat_3780').length).toBeGreaterThan(0)
    expect(within(targets).getByText('1 ta kurs o‘zgarishi (kamida 60 kerak)')).toBeTruthy()
    expect(within(targets).getByText('Birjaning kunlik narx oralig‘i (uzex.uz) oynada yo‘q')).toBeTruthy()
    expect(within(panel).queryByText(/mos kelmadi/)).toBeNull()

    // No observed exchange stress: the shock is the scenario's labelled assumption, read from the stored scenario.
    expect(
      await within(panel).findByText(/Ssenariy: ulgurji narx zarbasi \+10(,00)?%, 90-kundan\. Hajmi kuzatilmagan: ssenariy farazi \(Birja ma’lumoti yo‘q: 10% — ssenariy farazi\)\./),
    ).toBeTruthy()
    expect(within(panel).queryByText(/Hajmi kuzatilgan/)).toBeNull()

    expect(within(panel).getByRole('link', { name: /Simulyatorda ochish/ }).getAttribute('href')).toBe(`/simulyator?origin=simulated&run=${SCENARIO_RUN}`)
  })

  it('says there is no current calibrated run, with the reason and next step and no result number, when none exists', async () => {
    const calls = stubApi((call) =>
      call.url.pathname.endsWith('/simulation/runs') ? { body: { items: [], total: 0, limit: 20, offset: 0 } } : recorded(call),
    )
    renderPanel(true)
    const panel = await screen.findByRole('region', { name: 'Bozor simulyatsiyasi' })
    expect(await within(panel).findByText('Joriy kalibrlangan hisob yo‘q')).toBeTruthy()
    expect(within(panel).getByText(new RegExp(`Faol to‘plam «${REC.parameters.name}» bilan yakunlangan juft hisob yo‘q`))).toBeTruthy()
    expect(within(panel).getByText(/Keyingi qadam: faol to‘plam bilan bazaviy va ssenariy hisobini/)).toBeTruthy()
    expect(within(panel).getByRole('link', { name: 'Simulyatorni ochish' })).toBeTruthy()
    expect(panel.textContent).not.toMatch(/%|so‘m/)
    expect(calls.some((c) => /\/(results|consumer-impact|compare)$/.test(c.url.pathname))).toBe(false)
  })

  it('does not call a run current when the active set did not come from a calibration', async () => {
    // The server's answer with no active set (modules/simulation/parameters_api.py current_parameters).
    const defaults = { ...REC.parameters, id: null, status: 'defaults', calibration_run_id: null, name: 'Boshlang‘ich ro‘yxat', note_uz: 'Faol kalibrlangan to‘plam yo‘q: barcha qiymatlar ssenariy farazlari.' }
    stubApi((call) => (call.url.pathname.endsWith('/simulation/parameters') ? { body: defaults } : recorded(call)))
    renderPanel()
    expect(await screen.findByText('Joriy kalibrlangan hisob yo‘q')).toBeTruthy()
    expect(screen.getByText(/Faol kalibrlangan to‘plam yo‘q: barcha qiymatlar ssenariy farazlari\./)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Oxirgi hisob (joriy emas)' }).getAttribute('href')).toBe(`/simulyator?origin=simulated&run=${SCENARIO_RUN}`)
    expect(screen.queryByRole('link', { name: 'Simulyatorni ochish' })).toBeNull()
  })

  it('shows the API problem instead of numbers when the runs cannot be read', async () => {
    stubApi((call) =>
      call.url.pathname.endsWith('/simulation/runs')
        ? { status: 403, body: { title: 'Ruxsat yo‘q', status: 403, detail: 'market.read kerak' } }
        : recorded(call),
    )
    renderPanel()
    await waitFor(() => expect(screen.getByText(/market\.read kerak|Ruxsat yo‘q/)).toBeTruthy())
  })

  it('reads further pages when detector-evaluation runs fill the first one', async () => {
    const evaluationRuns = REC.runs.items.filter(isEvaluationRun)
    expect(evaluationRuns.length).toBeGreaterThan(0)
    const total = 20 + REC.runsCalibrated.items.length
    const calls = stubApi((call) => {
      if (!call.url.pathname.endsWith('/simulation/runs')) return recorded(call)
      const offset = Number(call.url.searchParams.get('offset') ?? 0)
      return { body: { items: offset === 0 ? evaluationRuns : REC.runsCalibrated.items, total, limit: 20, offset } }
    })
    renderPanel()
    expect(await screen.findByRole('link', { name: /Simulyatorda ochish/ })).toBeTruthy()
    const offsets = calls.filter((c) => c.url.pathname.endsWith('/simulation/runs')).map((c) => c.url.searchParams.get('offset'))
    expect(offsets).toEqual(['0', '20'])
  })

  it('names an estimate the server rejected on validation (server change 7d3f99f: rejected, not stored)', async () => {
    // The recorded calibration with its seasonal estimate marked the way the newer server reports a rejection.
    const results = REC.calibration.results as { estimates: { parameter: string; rejected?: string[] }[] }
    const estimates = results.estimates.map((e) =>
      e.parameter === 'seasonal_amplitude_pct' ? { ...e, consistent: null, rejected: ['validation_failed: z outside ±2'] } : e,
    )
    const calibration = { ...REC.calibration, results: { ...results, estimates } }
    stubApi((call) => (call.url.pathname.endsWith(`/calibration/runs/${CALIBRATION_ID}`) ? { body: calibration } : recorded(call)))
    renderPanel()
    expect(await screen.findByText(/mos kelmadi: .*Mavsumiy amplituda, %/)).toBeTruthy()
  })

  it('describes an observed stress by its published price bound when the server reports one (shape of 9d001e8)', async () => {
    // The recorded run has no observed stress (open window only); this stress object is an illustrative test input
    // in the server's shape, dated inside an open four-week window.
    const stress = { pct: 3.5, from: '2026-11-03', to: '2026-12-01', trading_days: 20, bound: 'range_max', dataset_id: 'test_exchange_range' }
    const runs = {
      ...REC.runsCalibrated,
      items: REC.runsCalibrated.items.map((r) => (r.id === SCENARIO_RUN ? { ...r, summary: { ...r.summary, stress } } : r)),
    }
    const calls = stubApi((call) => (call.url.pathname.endsWith('/simulation/runs') ? { body: runs } : recorded(call)))
    renderPanel()
    expect(
      await screen.findByText(/\+3,50%\. Hajmi kuzatilgan: uzex\.uz shakar sotuvchisining e’lon qilingan maksimal narxi bo‘yicha 20 savdo kunidagi eng katta o‘sish .*manba test_exchange_range/),
    ).toBeTruthy()
    expect(screen.queryByText(/ssenariy farazi/)).toBeNull()
    expect(calls.some((c) => /\/simulation\/scenarios\/[^/]+$/.test(c.url.pathname))).toBe(false)
  })
})
