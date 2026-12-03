/**
 * Recorded API responses for the simulator tests: the calibrated sugar-market showcase run
 * (modules/simulation/showcase.py --activate, platform/v1 21b9806 with session/simulation 61dd2f5 and ebdb5c8) on a
 * throwaway database, open-window snapshot snp_20261202T201452_f6d837 (README decision 13: no uzex.uz rows outside the
 * open 4-week window, so the exchange targets are insufficient and the stress is the labelled 10% assumption; the
 * district file tuman-kuzatuv.csv is quarantined by xray-data 426bc2d, so the district dispersion target is
 * insufficient too). Calibrated from the active set as it stood, with no manual change: every carried-over record
 * shows its origin (61dd2f5), here 25 registry defaults and 4 re-estimated from siat_3780. Recorded on 2026-12-02
 * through the real API (GET/POST /api/v1/simulation/*, /calibration/runs, /detector-evaluations,
 * /observations/datasets). Lists keep the items created since this recording series began (2026-12-02 12:44 UTC):
 * this showcase pair, the earlier showcase pair it supersedes, one manual run pair of the evaluation scenario and its
 * detector evaluations. Trimmed only: result tables keep a few stored periods (the first days, the days around the
 * day-90 shock, the last), calibration grids three points, the agent page six agents. No value was edited.
 */
import { vi } from 'vitest'
import agents from './fixtures/agents.json'
import calibration from './fixtures/calibration.json'
import calibrations from './fixtures/calibrations.json'
import compareDay from './fixtures/compare-day.json'
import compareWeek from './fixtures/compare-week.json'
import evaluations from './fixtures/evaluations.json'
import impactMonth from './fixtures/impact-month.json'
import impactRegion from './fixtures/impact-region.json'
import impactTotal from './fixtures/impact-total.json'
import observationsBaseline from './fixtures/observations-baseline.json'
import observationsScenario from './fixtures/observations-scenario.json'
import parameters from './fixtures/parameters.json'
import resultsDayBaseline from './fixtures/results-day-baseline.json'
import resultsDayScenario from './fixtures/results-day-scenario.json'
import resultsWeekBaseline from './fixtures/results-week-baseline.json'
import resultsWeekScenario from './fixtures/results-week-scenario.json'
import runs from './fixtures/runs.json'
import runsCalibrated from './fixtures/runs-calibrated.json'
import scenarioInvalid from './fixtures/scenario-invalid.json'
import scenarios from './fixtures/scenarios.json'
import { calibrationOf, summaryOf } from './model'
import type {
  Admissibility,
  AgentPage,
  AnalyticResult,
  CalibrationRun,
  DetectorEvaluation,
  ObservationPage,
  Page,
  ParameterSet,
  RunList,
  Scenario,
} from './types'

export const SCENARIO_RUN = '01a23865-d2ee-731a-a3a1-5ed301b7a617'
export const BASELINE_RUN = '01a23865-d2ee-736b-af96-de5df582c590'
export const SCENARIO_ID = '01a23865-d2cd-7c23-bd24-2c7c555dec0d'
export const CALIBRATION_ID = '01a23865-cfb7-7e06-9510-c41a4325462f'

const as = <T>(value: unknown) => value as T

export const REC = {
  agents: as<AgentPage>(agents),
  calibration: as<CalibrationRun>(calibration),
  calibrations: as<Page<CalibrationRun>>(calibrations),
  compareDay: as<AnalyticResult>(compareDay),
  compareWeek: as<AnalyticResult>(compareWeek),
  evaluations: as<Page<DetectorEvaluation>>(evaluations),
  impactMonth: as<AnalyticResult>(impactMonth),
  impactRegion: as<AnalyticResult>(impactRegion),
  impactTotal: as<AnalyticResult>(impactTotal),
  observationsBaseline: as<ObservationPage>(observationsBaseline),
  observationsScenario: as<ObservationPage>(observationsScenario),
  parameters: as<ParameterSet>(parameters),
  resultsDayBaseline: as<AnalyticResult>(resultsDayBaseline),
  resultsDayScenario: as<AnalyticResult>(resultsDayScenario),
  resultsWeekBaseline: as<AnalyticResult>(resultsWeekBaseline),
  resultsWeekScenario: as<AnalyticResult>(resultsWeekScenario),
  runs: as<Page<RunList>>(runs),
  runsCalibrated: as<Page<RunList>>(runsCalibrated),
  scenarioInvalid: as<Scenario>(scenarioInvalid),
  scenarios: as<Page<Scenario>>(scenarios),
}

export interface Call {
  method: string
  url: URL
  body: unknown
}

export type Handler = (call: Call) => { status?: number; body: unknown } | undefined

/**
 * The server's calibration verdict (xray-simulation 7c53df5) came after these recordings. A recorded run on a set the
 * recorded calibrations produced gets the verdict the server gives on the snapshot it was recorded on: admissible.
 */
export function verdict(run: RunList, change: Partial<Admissibility> = {}): Admissibility {
  const snapshot = summaryOf(run).snapshot_id
  return {
    status: 'admissible',
    sources_admissible: true,
    label_uz: 'Kalibrlash manbalari joriy snapshotda o‘zgarmagan',
    calibration_run_id: String(summaryOf(run).calibration_run_id ?? CALIBRATION_ID),
    calibration_snapshot_id: typeof snapshot === 'string' ? snapshot : null,
    current_snapshot_id: typeof snapshot === 'string' ? snapshot : null,
    targets_checked: 3,
    problems: [],
    note_uz: null,
    ...change,
  }
}

function withVerdict(run: RunList): RunList {
  return calibrationOf(run, REC.calibrations.items) ? { ...run, calibration_admissibility: verdict(run) } : run
}

/** The recorded responses by route; `undefined` for a route the recordings do not cover (the stub answers 404). */
export const recorded: Handler = ({ method, url, body }) => {
  const p = url.pathname.replace('/api/v1', '')
  const q = url.searchParams
  const run = /^\/simulation\/runs\/([^/]+)\/([a-z-]+)$/.exec(p)
  if (run) {
    const [, id, what] = run
    const scenario = id === SCENARIO_RUN
    if (what === 'results') {
      const day = q.get('freq') === 'day'
      return { body: day ? (scenario ? REC.resultsDayScenario : REC.resultsDayBaseline) : scenario ? REC.resultsWeekScenario : REC.resultsWeekBaseline }
    }
    if (what === 'consumer-impact') {
      const group = q.get('group_by')
      return { body: group === 'month' ? REC.impactMonth : group === 'region' ? REC.impactRegion : REC.impactTotal }
    }
    if (what === 'agents') return { body: REC.agents }
    if (what === 'observations') return { body: scenario ? REC.observationsScenario : REC.observationsBaseline }
    return undefined
  }
  const one = /^\/simulation\/runs\/([^/]+)$/.exec(p)
  if (one && method === 'GET') {
    const found = [...REC.runs.items, ...REC.runsCalibrated.items].find((r) => r.id === one[1])
    return found ? { body: withVerdict(found) } : undefined
  }
  if (p === '/simulation/runs' && method === 'GET') {
    const page = q.get('calibrated') === 'true' ? REC.runsCalibrated : REC.runs
    return { body: { ...page, items: page.items.map(withVerdict) } }
  }
  if (p === '/simulation/scenarios') return method === 'POST' ? { status: 201, body: REC.scenarioInvalid } : { body: REC.scenarios }
  const scenario = /^\/simulation\/scenarios\/([^/]+)$/.exec(p)
  if (scenario && method === 'GET') {
    const found = REC.scenarios.items.find((s) => s.id === scenario[1])
    return found ? { body: found } : undefined
  }
  if (p === '/simulation/compare') return { body: (body as { freq?: string }).freq === 'day' ? REC.compareDay : REC.compareWeek }
  if (p === '/simulation/parameters') return { body: REC.parameters }
  if (p === '/calibration/runs') return { body: REC.calibrations }
  if (p === `/calibration/runs/${CALIBRATION_ID}`) return { body: REC.calibration }
  if (p === '/detector-evaluations') return { body: REC.evaluations }
  return undefined
}

/** Replaces fetch with the handler; returns the calls made. Unknown routes answer a 404 problem. */
export function stubApi(handler: Handler = recorded) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const url = new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url, 'http://localhost')
      const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()
      const raw = init?.body ?? (input instanceof Request && method !== 'GET' ? await input.clone().text() : null)
      const call = { method, url, body: typeof raw === 'string' && raw ? JSON.parse(raw) : null }
      calls.push(call)
      const answer = handler(call) ?? { status: 404, body: { title: 'Topilmadi', status: 404, detail: url.pathname } }
      const status = answer.status ?? 200
      return new Response(JSON.stringify(answer.body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}
