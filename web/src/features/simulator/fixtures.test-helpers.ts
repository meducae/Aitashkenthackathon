/**
 * Recorded API responses for the simulator tests: the calibrated sugar-market showcase run
 * (modules/simulation/showcase.py, session/simulation 1f6cb09) on a throwaway database, snapshot
 * snp_20261202T091450_8f95ab, recorded on 2026-12-02 through the real API (GET/POST /api/v1/simulation/*,
 * /calibration/runs, /detector-evaluations). Trimmed only: result tables keep a few stored periods (the first days, the
 * days around the day-90 stress, the last), the calibration list keeps the showcase calibration, the agent page six
 * agents, the evaluation list two runs. No value was edited.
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
import type {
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

export const SCENARIO_RUN = '01a23618-a64c-7d41-beaf-c884206645bf'
export const BASELINE_RUN = '01a23618-a64c-7554-bb6d-5355aa7061e3'
export const SCENARIO_ID = '01a23618-a648-7ca7-ac02-619e9d5dab13'
export const CALIBRATION_ID = '01a23618-a371-7435-88e7-a5eb8950b648'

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
    return found ? { body: found } : undefined
  }
  if (p === '/simulation/runs' && method === 'GET') return { body: q.get('calibrated') === 'true' ? REC.runsCalibrated : REC.runs }
  if (p === '/simulation/scenarios') return method === 'POST' ? { status: 201, body: REC.scenarioInvalid } : { body: REC.scenarios }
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
