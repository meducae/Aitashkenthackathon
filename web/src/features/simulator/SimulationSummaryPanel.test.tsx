// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { formatDate, formatNumber } from '../../lib/format'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { type Call, CALIBRATION_ID, REC, SCENARIO_RUN, recorded, stubApi } from './fixtures.test-helpers'
import { calibrationTargets, factOf, SIM_LABEL, withoutTitle } from './model'
import { SimulationSummaryPanel, SUMMARY_TITLE } from './SimulationSummaryPanel'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))

vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
afterEach(() => vi.unstubAllGlobals())

function renderPanel(canRun = false, headingLevel?: 2 | 3) {
  permissions.clear()
  permissions.add('simulation.read')
  if (canRun) permissions.add('simulation.run')
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <SimulationSummaryPanel headingLevel={headingLevel} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

/** The recorded answers with GET /simulation/parameters replaced. */
const withActive = (active: unknown) => (call: Call) =>
  call.url.pathname.endsWith('/simulation/parameters') ? { body: active } : recorded(call)

// The server's answer when no set is active (modules/simulation/parameters_api.py current_parameters), with the
// recorded registry records.
const DEFAULTS = {
  ...REC.parameters,
  id: null,
  name: 'Boshlang‘ich ro‘yxat',
  version: null,
  status: 'defaults',
  calibration_run_id: null,
  note_uz: 'Faol kalibrlangan to‘plam yo‘q: barcha qiymatlar ssenariy farazlari.',
}

const finished = formatDate(REC.runsCalibrated.items.find((r) => r.id === SCENARIO_RUN)!.finished_at!.slice(0, 10))

describe('SimulationSummaryPanel', () => {
  it('shows the current calibrated run with the server’s figures, intervals and the simulation label', async () => {
    const calls = stubApi()
    renderPanel()
    const panel = await screen.findByRole('region', { name: SUMMARY_TITLE })
    const diff = factOf(REC.compareWeek, 'final_period_diff_pct')!
    expect(await within(panel).findByText(`+${formatNumber(diff.value as number, 2)} %`)).toBeTruthy()
    expect(within(panel).getByText(diff.label_uz)).toBeTruthy()
    expect(within(panel).getByText(diff.note!)).toBeTruthy()
    for (const name of ['per_unit_diff', 'fixed_basket_diff']) {
      const f = factOf(REC.impactTotal, name)!
      expect(await within(panel).findByText(f.note!)).toBeTruthy()
      expect(within(panel).getByText(f.label_uz)).toBeTruthy()
    }
    const targets = calibrationTargets(REC.calibration)
    const based = targets.filter((t) => t.status === 'ok').length
    expect(await within(panel).findByText(`${formatNumber(based)} / ${formatNumber(targets.length)}`)).toBeTruthy()
    expect(within(panel).getByText(SIM_LABEL)).toBeTruthy()
    expect(within(panel).getByRole('img', { name: /haftalik, simulyatsiya/ })).toBeTruthy()
    expect(within(panel).getByRole('link', { name: 'Simulyatorda ochish' }).getAttribute('href')).toBe(`/simulyator?origin=simulated&run=${SCENARIO_RUN}`)
    expect(within(panel).queryByText('Joriy kalibrlangan hisob yo‘q')).toBeNull()
    // small pages for the command center, the evaluation runs left out by the server, the active set's calibration read
    const runCalls = calls.filter((c) => c.url.pathname.endsWith('/simulation/runs'))
    expect(runCalls.map((c) => [c.url.searchParams.get('limit'), c.url.searchParams.get('evaluation')])).toEqual([['20', 'false']])
    expect(calls.some((c) => c.url.pathname.endsWith(`/calibration/runs/${CALIBRATION_ID}`))).toBe(true)
  })

  it('says there is no current calibrated run when the active set is the registry defaults, in the server’s words', async () => {
    const calls = stubApi(withActive(DEFAULTS))
    renderPanel()
    const panel = await screen.findByRole('region', { name: SUMMARY_TITLE })
    expect(await within(panel).findByText('Joriy kalibrlangan hisob yo‘q')).toBeTruthy()
    expect(within(panel).getByText(new RegExp(DEFAULTS.note_uz))).toBeTruthy()
    expect(within(panel).getByText(/kuzatilgan narxlar bo‘yicha kalibrlash/)).toBeTruthy()
    // the newest calibrated run is offered only as a link, marked not current; none of its numbers are shown
    expect(within(panel).getByRole('link', { name: 'Oxirgi hisob (joriy emas)' }).getAttribute('href')).toBe(`/simulyator?origin=simulated&run=${SCENARIO_RUN}`)
    expect(within(panel).queryByText(factOf(REC.compareWeek, 'final_period_diff_pct')!.label_uz)).toBeNull()
    expect(calls.some((c) => /\/(results|consumer-impact)$/.test(c.url.pathname) || c.url.pathname.endsWith('/compare'))).toBe(false)
  })

  it('says «Joriy kalibrlangan hisob yo‘q» once when the server’s note opens with it', async () => {
    // The server's note when the active set was skipped because its calibration no longer holds (decision 13).
    const skipped = { ...DEFAULTS, note_uz: 'Joriy kalibrlangan hisob yo‘q: faol to‘plamning kalibrlash manbalari joriy snapshotda o‘zgargan.' }
    stubApi(withActive(skipped))
    renderPanel()
    const panel = await screen.findByRole('region', { name: SUMMARY_TITLE })
    expect(await within(panel).findByText('Joriy kalibrlangan hisob yo‘q')).toBeTruthy()
    expect(within(panel).getByText(/Faol to‘plamning kalibrlash manbalari joriy snapshotda o‘zgargan\./)).toBeTruthy()
    expect(panel.textContent!.match(/Joriy kalibrlangan hisob yo‘q/g)).toHaveLength(1)
  })

  it('drops only the repeated title from a note', () => {
    expect(withoutTitle('Joriy kalibrlangan hisob yo‘q: faol to‘plam eskirgan.')).toBe('Faol to‘plam eskirgan.')
    expect(withoutTitle('Joriy kalibrlangan hisob yo‘q')).toBeNull()
    expect(withoutTitle(DEFAULTS.note_uz)).toBe(DEFAULTS.note_uz)
    expect(withoutTitle(null)).toBeNull()
  })

  it('never shows an older set’s run as current after another set became active', async () => {
    // The recorded page was read with limit=2 (total 12); here those two runs are all the calibrated runs there are.
    const all = { ...REC.runsCalibrated, total: REC.runsCalibrated.items.length, limit: 20 }
    const later = { ...REC.parameters, id: 'set-activated-later', calibration_run_id: 'calibration-later', name: 'Kalibrlash — keyingi' }
    const calls = stubApi((call) =>
      call.url.pathname.endsWith('/simulation/runs') ? { body: all } : withActive(later)(call),
    )
    renderPanel()
    const panel = await screen.findByRole('region', { name: SUMMARY_TITLE })
    expect(await within(panel).findByText('Joriy kalibrlangan hisob yo‘q')).toBeTruthy()
    expect(within(panel).getByText(new RegExp(`Oxirgi kalibrlangan hisob \\(${finished}\\) boshqa parametrlar to‘plami bilan hisoblangan`))).toBeTruthy()
    expect(within(panel).getByText(/«Kalibrlash — keyingi» bilan juft hisob yo‘q/)).toBeTruthy()
    expect(within(panel).getByRole('link', { name: 'Oxirgi hisob (joriy emas)' })).toBeTruthy()
    expect(calls.some((c) => c.url.pathname.endsWith('/compare'))).toBe(false)
    // the search read every calibrated run there is before saying so
    expect(within(panel).queryByText(/so‘nggi/i)).toBeNull()
  })

  it('says how many runs it searched when it stopped before the end of the list', async () => {
    // Each page holds a distinct copy of the recorded pair (new ids, same older set); 1000 runs exist in all.
    const renamed = (id: string, offset: number) => `${id.slice(0, -4)}${String(offset).padStart(4, '0')}`
    const pageAt = (offset: number) =>
      REC.runsCalibrated.items.map((r) => ({ ...r, id: renamed(r.id, offset), paired_run_id: r.paired_run_id ? renamed(r.paired_run_id, offset) : null }))
    const calls = stubApi((call) => {
      if (call.url.pathname.endsWith('/simulation/parameters'))
        return { body: { ...REC.parameters, id: 'set-activated-later', calibration_run_id: 'calibration-later', name: 'Kalibrlash — keyingi' } }
      if (!call.url.pathname.endsWith('/simulation/runs')) return recorded(call)
      const offset = Number(call.url.searchParams.get('offset') ?? 0)
      return { body: { items: pageAt(offset), total: 1000, limit: 20, offset } }
    })
    renderPanel()
    const panel = await screen.findByRole('region', { name: SUMMARY_TITLE })
    const searched = 10 * REC.runsCalibrated.items.length
    expect(await within(panel).findByText(new RegExp(`so‘nggi ${formatNumber(searched)} ta kalibrlangan hisob ichida`))).toBeTruthy()
    expect(calls.filter((c) => c.url.pathname.endsWith('/simulation/runs')).map((c) => c.url.searchParams.get('offset'))).toEqual(
      ['0', '20', '40', '60', '80', '100', '120', '140', '160', '180'],
    )
  })

  it('stops at the newest pair when the active set came from no calibration, and says the set is not calibrated', async () => {
    const manual = { ...REC.parameters, calibration_run_id: null, note_uz: null, name: 'Qo‘lda tuzilgan to‘plam' }
    const calls = stubApi(withActive(manual))
    renderPanel()
    const panel = await screen.findByRole('region', { name: SUMMARY_TITLE })
    expect(await within(panel).findByText(/Faol parametrlar to‘plami «Qo‘lda tuzilgan to‘plam» kalibrlashdan olinmagan\./)).toBeTruthy()
    expect(within(panel).getByRole('link', { name: 'Oxirgi hisob (joriy emas)' })).toBeTruthy()
    expect(calls.filter((c) => c.url.pathname.endsWith('/simulation/runs'))).toHaveLength(1)
  })

  it('keeps a figure in place and says why when its answer fails, without hiding the others', async () => {
    stubApi((call) =>
      call.url.pathname.endsWith('/simulation/compare')
        ? { status: 503, body: { title: 'Xizmat vaqtincha mavjud emas', status: 503, detail: 'Taqqoslash hisoblanmadi' } }
        : recorded(call),
    )
    renderPanel()
    const panel = await screen.findByRole('region', { name: SUMMARY_TITLE })
    const figure = (await within(panel).findByText(/Olinmadi:/)).closest('div') as HTMLElement
    expect(within(figure).getByText('Oxirgi davrdagi narx farqi')).toBeTruthy()
    expect(within(figure).getByText(/Taqqoslash hisoblanmadi|Xizmat vaqtincha mavjud emas/)).toBeTruthy()
    expect(await within(panel).findByText(factOf(REC.impactTotal, 'per_unit_diff')!.note!)).toBeTruthy()
  })

  it('takes the host’s heading level, holds the summary’s shape while loading and labels itself as simulation', async () => {
    stubApi()
    renderPanel(false, 3)
    const panel = screen.getByRole('region', { name: SUMMARY_TITLE })
    expect(panel.querySelector('[aria-busy="true"]')).not.toBeNull()
    expect(panel.hasAttribute('data-simulated')).toBe(true)
    expect(within(panel).getByText('Simulyatsiya')).toBeTruthy()
    expect(within(panel).getByRole('heading', { level: 3, name: SUMMARY_TITLE })).toBeTruthy()
    expect(within(panel).getByText(SIM_LABEL)).toBeTruthy()
    expect(panel.textContent).not.toMatch(/[0-9]/)
    expect(await within(panel).findByRole('link', { name: 'Simulyatorda ochish' })).toBeTruthy()
    expect(panel.querySelector('[aria-busy]')).toBeNull()
  })

  it('offers the simulator as the next step to a user who may run', async () => {
    stubApi(withActive(DEFAULTS))
    renderPanel(true)
    expect(await screen.findByRole('link', { name: 'Simulyatorni ochish' })).toBeTruthy()
    expect(screen.queryByText(/simulation\.run ruxsati bor foydalanuvchi bajaradi/)).toBeNull()
  })

  it('shows the API problem with a retry instead of numbers when the active set cannot be read', async () => {
    stubApi((call) =>
      call.url.pathname.endsWith('/simulation/parameters')
        ? { status: 503, body: { title: 'Xizmat vaqtincha mavjud emas', status: 503, detail: 'Ma’lumotlar bazasi javob bermadi' } }
        : recorded(call),
    )
    renderPanel()
    const panel = await screen.findByRole('region', { name: SUMMARY_TITLE })
    expect(await within(panel).findByText(/Ma’lumotlar bazasi javob bermadi|Xizmat vaqtincha mavjud emas/)).toBeTruthy()
    expect(within(panel).getByRole('button', { name: /Qayta/ })).toBeTruthy()
    expect(within(panel).queryByText('Joriy kalibrlangan hisob yo‘q')).toBeNull()
  })
})
