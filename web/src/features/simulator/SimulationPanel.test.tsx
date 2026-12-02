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

    const runsCall = calls.find((c) => c.url.pathname.endsWith('/simulation/runs'))!
    expect(runsCall.url.searchParams.get('calibrated')).toBe('true')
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

    // Calibration targets with their observed sources; an insufficient target says why; a failed check is shown.
    const targets = await within(panel).findByRole('list', { name: /Kalibrlash maqsadlari/ })
    expect(within(targets).getByText('Oylik narx o‘sishi')).toBeTruthy()
    expect(within(targets).getAllByText('siat_3780').length).toBeGreaterThan(0)
    expect(within(targets).getByText('1 ta kurs o‘zgarishi (kamida 60 kerak)')).toBeTruthy()
    expect(within(panel).getByText(/mos kelmadi: Ulgurji narx o‘zgarishi ehtimoli, kunlik/)).toBeTruthy()

    expect(within(panel).getByRole('link', { name: /Simulyatorda ochish/ }).getAttribute('href')).toBe(`/simulyator/${SCENARIO_RUN}`)
  })

  it('explains how to make a calibrated run, without a single number, when none exists', async () => {
    stubApi((call) =>
      call.url.pathname.endsWith('/simulation/runs') ? { body: { items: [], total: 0, limit: 50, offset: 0 } } : recorded(call),
    )
    renderPanel(true)
    const panel = await screen.findByRole('region', { name: 'Bozor simulyatsiyasi' })
    expect(await within(panel).findByText('Kalibrlangan shakar bozori hisobi hali yo‘q')).toBeTruthy()
    expect(within(panel).getByText(/simulation\.run ruxsati/)).toBeTruthy()
    expect(within(panel).getByRole('link', { name: 'Simulyatorni ochish' })).toBeTruthy()
    expect(panel.textContent).not.toMatch(/[0-9]/)
  })

  it('does not call a run calibrated when no calibration produced its parameter set', async () => {
    stubApi((call) =>
      call.url.pathname.endsWith('/calibration/runs') ? { body: { items: [], total: 0, limit: 50, offset: 0 } } : recorded(call),
    )
    renderPanel()
    expect(await screen.findByText('Kalibrlangan shakar bozori hisobi hali yo‘q')).toBeTruthy()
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
    const total = 200 + REC.runsCalibrated.items.length
    const calls = stubApi((call) => {
      if (!call.url.pathname.endsWith('/simulation/runs')) return recorded(call)
      const offset = Number(call.url.searchParams.get('offset') ?? 0)
      return { body: { items: offset === 0 ? evaluationRuns : REC.runsCalibrated.items, total, limit: 200, offset } }
    })
    renderPanel()
    expect(await screen.findByRole('link', { name: /Simulyatorda ochish/ })).toBeTruthy()
    const offsets = calls.filter((c) => c.url.pathname.endsWith('/simulation/runs')).map((c) => c.url.searchParams.get('offset'))
    expect(offsets).toEqual(['0', '200'])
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

  it('describes the stress by its published price bound when the server reports one (9d001e8)', async () => {
    const runs = {
      ...REC.runsCalibrated,
      items: REC.runsCalibrated.items.map((r) =>
        r.id === SCENARIO_RUN
          ? { ...r, summary: { ...r.summary, stress: { ...(r.summary?.stress as object), bound: 'range_max', dataset_id: 'sugar~99742f62' } } }
          : r,
      ),
    }
    stubApi((call) => (call.url.pathname.endsWith('/simulation/runs') ? { body: runs } : recorded(call)))
    renderPanel()
    expect(await screen.findByText(/e’lon qilingan maksimal narxi bo‘yicha .* savdo kunidagi eng katta o‘sish .*manba sugar~99742f62/)).toBeTruthy()
  })
})
