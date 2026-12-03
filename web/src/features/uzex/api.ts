/**
 * Surveillance API calls for /uzex (contracts/surveillance.py). Every figure on these screens comes from these
 * responses; the client formats, it never computes prices, changes or episodes.
 */
import { keepPreviousData, useMutation, useQueries, useQuery } from '@tanstack/react-query'
import { ApiProblem, getJson, rawFetch } from '../../api/client'
import { useAuth } from '../../app/auth'
import { toQueryString } from './filters'
import type {
  EnterpriseSeries,
  Episode,
  EpisodeQuery,
  MatrixRequest,
  MatrixResponse,
  MonitoringRule,
  Page,
  SignalQuery,
  SurveillanceDataset,
  SurveillanceRunOut,
  SurveillanceSignal,
  UploadVerification,
} from './types'

const BASE = '/api/v1/surveillance'

export const surveillanceKeys = {
  datasets: ['surveillance', 'datasets'] as const,
  rules: ['surveillance', 'rules'] as const,
  matrix: (q: MatrixRequest) => ['surveillance', 'matrix', q] as const,
  series: (entityId: string, q: SeriesQuery) => ['surveillance', 'series', entityId, q] as const,
  episodes: (q: EpisodeQuery) => ['surveillance', 'episodes', q] as const,
  signals: (q: SignalQuery) => ['surveillance', 'signals', q] as const,
  runs: (datasetId: string) => ['surveillance', 'runs', datasetId] as const,
}

/** The server has no analytical snapshot yet (503 no_snapshot): a state of the deployment, not a transient error. */
export function isNoSnapshot(error: unknown): boolean {
  return error instanceof ApiProblem && error.code === 'no_snapshot'
}

export function useDatasets() {
  return useQuery({
    queryKey: surveillanceKeys.datasets,
    queryFn: ({ signal }) => getJsonSignal<SurveillanceDataset[]>(`${BASE}/datasets`, undefined, signal),
    staleTime: 5 * 60_000,
    retry: (count, error) => !isNoSnapshot(error) && !(error instanceof ApiProblem && error.status < 500) && count < 2,
  })
}

export function useRules() {
  return useQuery({
    queryKey: surveillanceKeys.rules,
    queryFn: ({ signal }) => getJsonSignal<MonitoringRule[]>(`${BASE}/rules`, undefined, signal),
    staleTime: 10 * 60_000,
  })
}

export function useMatrix(query: MatrixRequest | null) {
  return useQuery({
    queryKey: query ? surveillanceKeys.matrix(query) : ['surveillance', 'matrix', 'none'],
    queryFn: ({ signal }) => getJsonSignal<MatrixResponse>(`${BASE}/uzex/matrix`, query!, signal),
    enabled: query !== null,
    // Paging and filter changes keep the previous page on screen (marked as updating) instead of flashing a skeleton.
    placeholderData: keepPreviousData,
  })
}

export interface SeriesQuery {
  dataset_id: string
  product_key: string
  price_type: string
}

export function useEnterpriseSeries(entityId: string | undefined, query: SeriesQuery | null) {
  return useQuery({
    queryKey: entityId && query ? surveillanceKeys.series(entityId, query) : ['surveillance', 'series', 'none'],
    queryFn: ({ signal }) =>
      getJsonSignal<EnterpriseSeries>(`${BASE}/uzex/enterprises/${encodeURIComponent(entityId!)}`, query!, signal),
    enabled: Boolean(entityId && query),
  })
}

/** The Excel export for exactly the applied filters (GET, same parameters as the matrix; needs market.export). */
export function matrixExportHref(query: MatrixRequest): string {
  const filters: Partial<MatrixRequest> = { ...query }
  delete filters.limit
  delete filters.offset
  return `${BASE}/uzex/matrix.xlsx?${toQueryString(filters)}`
}

/** POST /surveillance/verify-upload: multipart `file` (price observation CSV v1) and the declared `data_class`. */
export function useVerifyUpload() {
  return useMutation({
    mutationFn: async ({ file, dataClass }: { file: File; dataClass: string }) => {
      const body = new FormData()
      body.append('file', file)
      body.append('data_class', dataClass)
      const response = await rawFetch(`${BASE}/verify-upload`, { method: 'POST', body })
      return (await response.json()) as UploadVerification
    },
  })
}

async function getJsonSignal<T>(path: string, query: object | undefined, signal: AbortSignal): Promise<T> {
  const qs = query ? toQueryString(query) : ''
  const response = await rawFetch(qs ? `${path}?${qs}` : path, { signal })
  return (await response.json()) as T
}

export function useEpisodes(query: EpisodeQuery | null) {
  return useQuery({
    queryKey: query ? surveillanceKeys.episodes(query) : ['surveillance', 'episodes', 'none'],
    queryFn: ({ signal }) => getJsonSignal<Page<Episode>>(`${BASE}/price-episodes`, query!, signal),
    enabled: query !== null,
    placeholderData: keepPreviousData,
  })
}

/** Signals need `signals.read`; pass null to skip the call without that permission. */
export function useSignals(query: SignalQuery | null) {
  return useQuery({
    queryKey: query ? surveillanceKeys.signals(query) : ['surveillance', 'signals', 'none'],
    queryFn: ({ signal }) => getJsonSignal<Page<SurveillanceSignal>>(`${BASE}/signals`, query!, signal),
    enabled: query !== null,
    placeholderData: keepPreviousData,
  })
}

/** Surveillance runs per dataset, newest first: when each dataset's episodes and signals were last computed. */
export function useRunsByDataset(datasetIds: readonly string[]) {
  return useQueries({
    queries: datasetIds.map((id) => ({
      queryKey: surveillanceKeys.runs(id),
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        getJsonSignal<SurveillanceRunOut[]>(`${BASE}/runs`, { dataset_id: id }, signal),
      staleTime: 60_000,
    })),
  })
}

/** The server's cap on signal keys per GET /cases (investigations api MAX_SIGNAL_KEYS) and its page limit. */
const CASE_KEYS_PER_REQUEST = 50
const CASE_PAGE_LIMIT = 200
/** Case statuses that still take work, as HypothesisEntry counts them (features/hypotheses/entry.tsx). */
export const OPEN_CASE_STATUSES = ['open', 'in_review', 'awaiting_evidence', 'escalated'] as const
const OPEN_CASE = new Set<string>(OPEN_CASE_STATUSES)
const NO_CASES: ReadonlyMap<string, { id: string }> = new Map()

export interface SignalCases {
  /** Still looking: a host shows no case action yet, rather than a "new case" that may duplicate one. */
  pending: boolean
  /** The lookup failed: hosts let each entry look itself up. */
  failed: boolean
  /** Signal key -> the open case holding it. A key without an entry has no open case. */
  byKey: ReadonlyMap<string, { id: string }>
}

interface CaseRow {
  id: string
  status: string
  matched_signal_keys?: string[]
}

/**
 * The open investigations of many signals in one request per 50 keys (GET /cases?signal_key=…; the server answers
 * with matched_signal_keys, the requested keys each case holds), so a list of signal cards makes one lookup instead of
 * one per card. Hosts pass the result to HypothesisEntry as `existingCase`. Without cases.read nothing is requested.
 * Callers that pass the same keys share the request (same query key).
 */
export function useOpenCasesForSignals(signalKeys: readonly string[]): SignalCases {
  const { can } = useAuth()
  const canRead = can('cases.read') || can('cases.read_all')
  const keys = [...new Set(signalKeys)].sort()
  const chunks: string[][] = []
  for (let i = 0; i < keys.length; i += CASE_KEYS_PER_REQUEST) chunks.push(keys.slice(i, i + CASE_KEYS_PER_REQUEST))
  return useQueries({
    queries: chunks.map((chunk) => ({
      queryKey: ['cases', 'by-signals', chunk],
      queryFn: () => getJson<{ items: CaseRow[] }>('/api/v1/cases', { signal_key: chunk, limit: CASE_PAGE_LIMIT }),
      enabled: canRead,
      staleTime: 60_000,
    })),
    combine: (results): SignalCases => {
      if (!canRead) return { pending: false, failed: false, byKey: NO_CASES }
      if (results.some((r) => r.isPending)) return { pending: true, failed: false, byKey: NO_CASES }
      if (results.some((r) => r.isError)) return { pending: false, failed: true, byKey: NO_CASES }
      const byKey = new Map<string, { id: string }>()
      for (const r of results) {
        for (const c of r.data?.items ?? []) {
          if (!OPEN_CASE.has(c.status)) continue
          for (const key of c.matched_signal_keys ?? []) if (!byKey.has(key)) byKey.set(key, { id: c.id })
        }
      }
      return { pending: false, failed: false, byKey }
    },
  })
}
