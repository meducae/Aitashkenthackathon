/**
 * Simulation laboratory API calls (/api/v1/simulation, /calibration, /detector-evaluations). Reads need `market.read`,
 * writes `simulation.run`. Every figure on the simulator screens and the dashboard panel comes from these responses:
 * the client joins and formats them, it never recomputes a price, an interval or an impact.
 */
import { useMemo } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson, rawFetch } from '../../api/client'
import { currentCalibratedRun, isEvaluationRun, pairOnSet, pairRuns, type ObservedSource } from './model'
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
const OBSERVATIONS = '/api/v1/observations'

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

/*
 * Query functions here do not read TanStack's AbortSignal, except the observation pages (§17). A query that reads it is
 * cancelled when its last observer unmounts, and React StrictMode unmounts every component once in development: each
 * request then went out twice, and the server computed both, because a sync FastAPI handler does not stop when the
 * client goes away. An unread signal lets the first request finish into the cache, where the remount finds it. The
 * observation pages keep it: scrubbing asks for many short-lived pages, and aborting the stale ones frees browser
 * connections for the current one.
 */
async function getSignal<T>(path: string, query: Record<string, unknown> | undefined, signal?: AbortSignal): Promise<T> {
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
export function useRuns(limit = 200, enabled = true) {
  return useQuery({
    queryKey: simKeys.runs,
    queryFn: () => getSignal<Page<RunList>>(`${SIM}/runs`, { limit }),
    enabled,
    refetchInterval: (query) => (query.state.data?.items.some(isActive) ? 1500 : false),
    staleTime: 10_000,
  })
}

const RUN_PAGE = 200
const RUN_PAGES_MAX = 5

export interface CalibratedRunsSearch {
  /** stop at the first analyst pair on this parameter set (the active set) instead of the first pair of any set */
  parameterSetId?: string | null
  pageSize?: number
  maxPages?: number
}

/**
 * Finished runs of one product made with a calibrated parameter set, newest first. The server filters by `calibrated`
 * and leaves detector-evaluation runs out (`evaluation=false`, session/simulation 7d3f99f; older servers ignore it).
 * Pages are read until an analyst's scenario run and its baseline are both in hand, on `parameterSetId` when given (at
 * most `maxPages` pages; `total` above `items.length` says the search stopped early).
 */
export async function fetchCalibratedRuns(
  product: string,
  signal?: AbortSignal,
  { parameterSetId = null, pageSize = RUN_PAGE, maxPages = RUN_PAGES_MAX }: CalibratedRunsSearch = {},
): Promise<Page<RunList>> {
  const items: RunList[] = []
  let total = 0
  const seen = new Set<string>()
  const found = () =>
    pairRuns(items).some(
      (p) => p.baseline !== null && !isEvaluationRun(p.scenario) && (parameterSetId === null || pairOnSet(p, parameterSetId)),
    )
  for (let page = 0; page < maxPages; page++) {
    const query = { calibrated: true, evaluation: false, product_key: product, status: 'succeeded', limit: pageSize, offset: page * pageSize }
    const got = await getSignal<Page<RunList>>(`${SIM}/runs`, query, signal)
    // Offset paging while runs are added can repeat a row on the next page: keep each run once.
    for (const run of got.items) {
      if (seen.has(run.id)) continue
      seen.add(run.id)
      items.push(run)
    }
    total = got.total
    if (found()) break
    if ((page + 1) * pageSize >= got.total || got.items.length === 0) break
  }
  return { items, total, limit: items.length, offset: 0 }
}

export function useCalibratedRuns(product: string, enabled = true, search: CalibratedRunsSearch = {}) {
  const { parameterSetId = null, pageSize = RUN_PAGE, maxPages = RUN_PAGES_MAX } = search
  return useQuery({
    queryKey: [...simKeys.runs, 'calibrated', product, parameterSetId, pageSize, maxPages] as const,
    queryFn: () => fetchCalibratedRuns(product, undefined, { parameterSetId, pageSize, maxPages }),
    enabled,
    staleTime: 30_000,
  })
}

/** The command center reads small pages: the current pair is normally among the newest runs. */
export const SUMMARY_SEARCH = { pageSize: 20, maxPages: 10 } as const

/**
 * The current calibrated run of a product (model.currentCalibratedRun): the active parameter set first, then calibrated
 * runs paged until a pair on that set appears. One rule for the command-center summary and the workspace panel.
 */
export function useCurrentCalibratedRun(product: string, search: Omit<CalibratedRunsSearch, 'parameterSetId'> = SUMMARY_SEARCH) {
  const active = useParameters()
  // A set that no calibration produced is never current: then the search only needs the newest pair (shown as a link).
  const setId = active.data?.calibration_run_id ? (active.data.id ?? null) : null
  const runs = useCalibratedRuns(product, active.isSuccess, { ...search, parameterSetId: setId })
  const state = useMemo(
    () =>
      active.data && runs.data
        ? currentCalibratedRun(runs.data.items, active.data, product, runs.data.total <= runs.data.items.length)
        : null,
    [active.data, runs.data, product],
  )
  return {
    active: active.data ?? null,
    state,
    error: active.error ?? runs.error,
    // Retry the side that failed: the runs query waits for the active set, so refetching it first would search blind.
    retry: () => void (active.isError ? active.refetch() : runs.refetch()),
  }
}

/** One run by id: the matched baseline of a scenario run when it is not on the listed page. */
export function useRun(runId: string | null) {
  return useQuery({
    queryKey: simKeys.run(runId ?? ''),
    queryFn: () => getSignal<RunList>(`${SIM}/runs/${runId}`, undefined),
    enabled: runId !== null,
    staleTime: 10_000,
  })
}

/** One stored scenario (its spec, shocks and notes included). */
export function useScenario(id: string | null) {
  return useQuery({
    queryKey: simKeys.scenario(id ?? ''),
    queryFn: () => getSignal<Scenario>(`${SIM}/scenarios/${id}`, undefined),
    enabled: id !== null,
    staleTime: 60_000,
  })
}

export function useScenarios(limit = 200) {
  return useQuery({
    queryKey: simKeys.scenarios,
    queryFn: () => getSignal<Page<Scenario>>(`${SIM}/scenarios`, { limit }),
    staleTime: 30_000,
  })
}

export function useParameters(enabled = true) {
  return useQuery({
    enabled,
    queryKey: simKeys.parameters,
    queryFn: () => getSignal<ParameterSet>(`${SIM}/parameters`, undefined),
    staleTime: 60_000,
  })
}

export function useCalibrations() {
  return useQuery({
    queryKey: simKeys.calibrations,
    queryFn: () => getSignal<Page<CalibrationRun>>('/api/v1/calibration/runs', { limit: 200 }),
    refetchInterval: (query) => (query.state.data?.items.some(isActive) ? 2000 : false),
    staleTime: 60_000,
  })
}

/** One calibration run with its observed targets (the dashboard reads the one a showcase run names). */
export function useCalibrationRun(id: string | null) {
  return useQuery({
    queryKey: [...simKeys.calibrations, id ?? ''] as const,
    queryFn: () => getSignal<CalibrationRun>(`/api/v1/calibration/runs/${id}`, undefined),
    enabled: id !== null,
    staleTime: Infinity,
  })
}

export function useEvaluations() {
  return useQuery({
    queryKey: simKeys.evaluations,
    queryFn: () => getSignal<Page<DetectorEvaluation>>('/api/v1/detector-evaluations', { limit: 100 }),
    refetchInterval: (query) => (query.state.data?.items.some(isActive) ? 2000 : false),
    staleTime: 10_000,
  })
}

/** Price paths with replicate intervals, external factors and (when the server has them) regional paths. */
export function useRunResults(runId: string | null, freq: Freq) {
  return useQuery({
    queryKey: simKeys.results(runId ?? '', freq),
    queryFn: () => getSignal<AnalyticResult>(`${SIM}/runs/${runId}/results`, { freq }),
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
    queryFn: () => fetchCompare(baselineId as string, scenarioId as string, freq),
    enabled: baselineId !== null && scenarioId !== null,
    staleTime: Infinity,
  })
}

export function useConsumerImpact(scenarioRunId: string | null, group: ImpactGroup) {
  return useQuery({
    queryKey: simKeys.impact(scenarioRunId ?? '', group),
    queryFn: () =>
      getSignal<AnalyticResult>(`${SIM}/runs/${scenarioRunId}/consumer-impact`, { group_by: group }),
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
    queryFn: () => getSignal<AgentPage>(`${SIM}/runs/${runId}/agents`, { limit: 1000 }),
    enabled: runId !== null,
    staleTime: Infinity,
  })
}

export function useCards(runId: string | null) {
  return useQuery({
    queryKey: simKeys.cards(runId ?? ''),
    queryFn: () => getSignal<AnalyticResult>(`${SIM}/runs/${runId}/cards`, undefined),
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

/** The observed monthly series behind a run's calibrated price level (model.observedSourceOf), from the data module. */
export function useObservedSeries(source: ObservedSource | null) {
  return useQuery({
    queryKey: ['observations', 'series', 'simulation-source', source] as const,
    queryFn: ({ signal }) =>
      getSignal<AnalyticResult>(`${OBSERVATIONS}/series`, { dataset_id: source!.dataset_id, product_key: source!.product_key, price_type: source!.price_type, freq: 'month' }, signal),
    enabled: source !== null,
    staleTime: 5 * 60_000,
  })
}
