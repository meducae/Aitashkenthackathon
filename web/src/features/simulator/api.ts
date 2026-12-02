/**
 * Simulation laboratory API calls (/api/v1/simulation, /calibration, /detector-evaluations). Reads need `market.read`,
 * writes `simulation.run`. Every figure on the simulator screens and the dashboard panel comes from these responses:
 * the client joins and formats them, it never recomputes a price, an interval or an impact.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson, rawFetch } from '../../api/client'
import { isEvaluationRun, pairRuns } from './model'
import type {
  AgentPage,
  AnalyticResult,
  CalibrationRun,
  DetectorEvaluation,
  DetectorEvaluationRequest,
  EvaluationRef,
  Freq,
  ImpactGroup,
  JobRef,
  ObservationPage,
  Page,
  ParameterSet,
  RunList,
  Scenario,
  ScenarioSpecIn,
} from './types'

const SIM = '/api/v1/simulation'

export const simKeys = {
  all: ['simulation'] as const,
  runs: ['simulation', 'runs'] as const,
  run: (id: string) => ['simulation', 'run', id] as const,
  scenarios: ['simulation', 'scenarios'] as const,
  scenario: (id: string) => ['simulation', 'scenario', id] as const,
  parameters: ['simulation', 'parameters'] as const,
  calibrations: ['simulation', 'calibrations'] as const,
  evaluations: ['simulation', 'evaluations'] as const,
  results: (id: string, freq: Freq) => ['simulation', 'results', id, freq] as const,
  compare: (baseline: string, scenario: string, freq: Freq) => ['simulation', 'compare', baseline, scenario, freq] as const,
  impact: (id: string, group: ImpactGroup) => ['simulation', 'impact', id, group] as const,
  observations: (id: string, q: ObservationQuery) => ['simulation', 'observations', id, q] as const,
  cards: (id: string) => ['simulation', 'cards', id] as const,
  agents: (id: string) => ['simulation', 'agents', id] as const,
}

async function getSignal<T>(path: string, query: Record<string, unknown> | undefined, signal: AbortSignal): Promise<T> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) value.forEach((v) => params.append(key, String(v)))
    else params.set(key, String(value))
  }
  const qs = params.toString()
  const response = await rawFetch(qs ? `${path}?${qs}` : path, { signal })
  return (await response.json()) as T
}

async function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const response = await rawFetch(path, { method: 'POST', body: JSON.stringify(body), signal })
  return (await response.json()) as T
}

const isActive = (r: { status: string }) => r.status === 'queued' || r.status === 'running'

/** Runs, newest first (the server's largest page). Polls while a run is queued or running. */
export function useRuns(limit = 200) {
  return useQuery({
    queryKey: simKeys.runs,
    queryFn: ({ signal }) => getSignal<Page<RunList>>(`${SIM}/runs`, { limit }, signal),
    refetchInterval: (query) => (query.state.data?.items.some(isActive) ? 1500 : false),
    staleTime: 10_000,
  })
}

const RUN_PAGE = 200
const RUN_PAGES_MAX = 5

/**
 * Finished runs of one product made with a calibrated parameter set, newest first (the dashboard panel). The server
 * filters by `calibrated`; the caller still checks each run's parameter set against the calibration runs. Detector
 * evaluations add many calibrated runs, so pages are read until an analyst's scenario run and its baseline are both in
 * hand (at most RUN_PAGES_MAX pages; `total` above `items.length` says the search stopped early).
 */
export async function fetchCalibratedRuns(product: string, signal?: AbortSignal): Promise<Page<RunList>> {
  const items: RunList[] = []
  let total = 0
  for (let page = 0; page < RUN_PAGES_MAX; page++) {
    // evaluation=false (session/simulation 7d3f99f) leaves detector-evaluation runs out; older servers ignore it and
    // the paging below still finds the pair.
    const query = { calibrated: true, evaluation: false, product_key: product, status: 'succeeded', limit: RUN_PAGE, offset: page * RUN_PAGE }
    const got = await getSignal<Page<RunList>>(`${SIM}/runs`, query, signal ?? new AbortController().signal)
    items.push(...got.items)
    total = got.total
    if (pairRuns(items).some((p) => p.baseline !== null && !isEvaluationRun(p.scenario))) break
    if ((page + 1) * RUN_PAGE >= got.total || got.items.length === 0) break
  }
  return { items, total, limit: items.length, offset: 0 }
}

export function useCalibratedRuns(product: string, enabled = true) {
  return useQuery({
    queryKey: [...simKeys.runs, 'calibrated', product] as const,
    queryFn: ({ signal }) => fetchCalibratedRuns(product, signal),
    enabled,
    staleTime: 30_000,
  })
}

/** One run by id: the matched baseline of a scenario run when it is not on the listed page. */
export function useRun(runId: string | null) {
  return useQuery({
    queryKey: simKeys.run(runId ?? ''),
    queryFn: ({ signal }) => getSignal<RunList>(`${SIM}/runs/${runId}`, undefined, signal),
    enabled: runId !== null,
    staleTime: 10_000,
  })
}

/** One stored scenario (its spec, shocks and notes included). */
export function useScenario(id: string | null) {
  return useQuery({
    queryKey: simKeys.scenario(id ?? ''),
    queryFn: ({ signal }) => getSignal<Scenario>(`${SIM}/scenarios/${id}`, undefined, signal),
    enabled: id !== null,
    staleTime: 60_000,
  })
}

export function useScenarios(limit = 200) {
  return useQuery({
    queryKey: simKeys.scenarios,
    queryFn: ({ signal }) => getSignal<Page<Scenario>>(`${SIM}/scenarios`, { limit }, signal),
    staleTime: 30_000,
  })
}

export function useParameters() {
  return useQuery({
    queryKey: simKeys.parameters,
    queryFn: ({ signal }) => getSignal<ParameterSet>(`${SIM}/parameters`, undefined, signal),
    staleTime: 60_000,
  })
}

export function useCalibrations() {
  return useQuery({
    queryKey: simKeys.calibrations,
    queryFn: ({ signal }) => getSignal<Page<CalibrationRun>>('/api/v1/calibration/runs', { limit: 200 }, signal),
    refetchInterval: (query) => (query.state.data?.items.some(isActive) ? 2000 : false),
    staleTime: 60_000,
  })
}

/** One calibration run with its observed targets (the dashboard reads the one a showcase run names). */
export function useCalibrationRun(id: string | null) {
  return useQuery({
    queryKey: [...simKeys.calibrations, id ?? ''] as const,
    queryFn: ({ signal }) => getSignal<CalibrationRun>(`/api/v1/calibration/runs/${id}`, undefined, signal),
    enabled: id !== null,
    staleTime: Infinity,
  })
}

export function useEvaluations() {
  return useQuery({
    queryKey: simKeys.evaluations,
    queryFn: ({ signal }) => getSignal<Page<DetectorEvaluation>>('/api/v1/detector-evaluations', { limit: 100 }, signal),
    refetchInterval: (query) => (query.state.data?.items.some(isActive) ? 2000 : false),
    staleTime: 10_000,
  })
}

/** Price paths with replicate intervals, external factors and (when the server has them) regional paths. */
export function useRunResults(runId: string | null, freq: Freq) {
  return useQuery({
    queryKey: simKeys.results(runId ?? '', freq),
    queryFn: ({ signal }) => getSignal<AnalyticResult>(`${SIM}/runs/${runId}/results`, { freq }, signal),
    enabled: runId !== null,
    staleTime: Infinity, // a finished run's artefact is immutable
  })
}

/** Scenario minus baseline, paired by replicate (common random numbers). A read, sent as POST by the API. */
export function fetchCompare(baselineId: string, scenarioId: string, freq: Freq, signal?: AbortSignal) {
  return postJson<AnalyticResult>(`${SIM}/compare`, { baseline_run_id: baselineId, scenario_run_id: scenarioId, freq }, signal)
}

export function useCompare(baselineId: string | null, scenarioId: string | null, freq: Freq) {
  return useQuery({
    queryKey: simKeys.compare(baselineId ?? '', scenarioId ?? '', freq),
    queryFn: ({ signal }) => fetchCompare(baselineId as string, scenarioId as string, freq, signal),
    enabled: baselineId !== null && scenarioId !== null,
    staleTime: Infinity,
  })
}

export function useConsumerImpact(scenarioRunId: string | null, group: ImpactGroup) {
  return useQuery({
    queryKey: simKeys.impact(scenarioRunId ?? '', group),
    queryFn: ({ signal }) =>
      getSignal<AnalyticResult>(`${SIM}/runs/${scenarioRunId}/consumer-impact`, { group_by: group }, signal),
    enabled: scenarioRunId !== null,
    staleTime: Infinity,
  })
}

export interface ObservationQuery {
  replicate?: number
  entity_id?: string
  date_from?: string
  date_to?: string
  limit?: number
  offset?: number
}

/** Stored simulated observations (after the observation model: gaps and recording errors are part of the data). */
export function useObservations(runId: string | null, q: ObservationQuery, enabled = true) {
  return useQuery({
    queryKey: simKeys.observations(runId ?? '', q),
    queryFn: ({ signal }) => getSignal<ObservationPage>(`${SIM}/runs/${runId}/observations`, { ...q }, signal),
    enabled: runId !== null && enabled,
    staleTime: Infinity,
  })
}

/** Virtual agents of a run with their assumed behaviour (withheld where the owner is not disclosed to detectors). */
export function useAgents(runId: string | null) {
  return useQuery({
    queryKey: simKeys.agents(runId ?? ''),
    queryFn: ({ signal }) => getSignal<AgentPage>(`${SIM}/runs/${runId}/agents`, { limit: 1000 }, signal),
    enabled: runId !== null,
    staleTime: Infinity,
  })
}

export function useCards(runId: string | null) {
  return useQuery({
    queryKey: simKeys.cards(runId ?? ''),
    queryFn: ({ signal }) => getSignal<AnalyticResult>(`${SIM}/runs/${runId}/cards`, undefined, signal),
    enabled: runId !== null,
    staleTime: Infinity,
  })
}

/** POST /simulation/scenarios: stores the spec with the server's validation report (units, channels, ranges). */
export function useCreateScenario() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (spec: ScenarioSpecIn) => postJson<Scenario>(`${SIM}/scenarios`, spec),
    onSuccess: () => client.invalidateQueries({ queryKey: simKeys.scenarios }),
  })
}

/** POST /simulation/runs (scenario + matched baseline), then the run rows created for the job. */
export function useStartRun() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (scenarioId: string) => {
      const job = await postJson<JobRef>(`${SIM}/runs`, { scenario_id: scenarioId, with_baseline: true, run_detectors: true })
      const runs = await getJson<Page<RunList>>(`${SIM}/runs`, { job_id: job.job_id, limit: 10 })
      return { job, runs: runs.items }
    },
    onSuccess: () => client.invalidateQueries({ queryKey: simKeys.runs }),
  })
}

export function useCancelRun() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => postJson<RunList>(`${SIM}/runs/${runId}/cancel`, {}),
    onSuccess: () => client.invalidateQueries({ queryKey: simKeys.runs }),
  })
}

export function useStartEvaluation() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (req: DetectorEvaluationRequest) => postJson<EvaluationRef>('/api/v1/detector-evaluations', req),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: simKeys.evaluations })
      void client.invalidateQueries({ queryKey: simKeys.runs })
    },
  })
}
