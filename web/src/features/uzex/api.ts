/**
 * Surveillance API calls for /uzex (contracts/surveillance.py). Every figure on these screens comes from these
 * responses; the client formats, it never computes prices, changes or episodes.
 */
import { keepPreviousData, useMutation, useQueries, useQuery } from '@tanstack/react-query'
import { ApiProblem, rawFetch } from '../../api/client'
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

/** The server's reference CSV v1 file and the class it is published with (X-Data-Class), as an uploadable File. */
export function useUploadSample() {
  return useMutation({
    mutationFn: async () => {
      const response = await rawFetch(`${BASE}/upload-sample`)
      const name = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? 'uzex-reference.csv'
      const file = new File([await response.blob()], name, { type: 'text/csv' })
      return { file, dataClass: response.headers.get('X-Data-Class') }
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
