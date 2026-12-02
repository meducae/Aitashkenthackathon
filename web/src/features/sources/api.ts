/**
 * Reads for /manbalar (Ma’lumot va metodologiya): the source registry, the current snapshot's inventory and quality,
 * ingestion runs, regulatory document versions, simulation parameters and calibration runs. Every figure on the
 * screen comes from these responses (contracts/sources.py, modules/sources, regulatory, simulation); the client only
 * formats.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ApiProblem, getJson } from '../../api/client'
import type { components } from '../../api/generated/openapi'

type Schemas = components['schemas']
export type SourceOut = Schemas['SourceOut']
export type SnapshotOut = Schemas['SnapshotOut']
export type DatasetInventoryOut = Schemas['DatasetInventoryOut']
export type DatasetQualityOut = Schemas['DatasetQualityOut']
export type IngestionRunOut = Schemas['IngestionRunOut']
export type IngestionRunDetail = Schemas['IngestionRunDetail']
export type DocumentOut = Schemas['DocumentOut']
export type ParameterSetOut = Schemas['ParameterSetOut']
export type CalibrationRunOut = Schemas['CalibrationRunOut']

export interface Page<T> {
  items: T[]
  total: number | null
  limit: number
  offset: number
}

export interface RunFilters {
  source: string | null
  status: string | null
  offset: number
}

export const RUNS_PAGE_SIZE = 25

/** No analytical snapshot exists yet (503 no_snapshot): a state of the deployment, not a transient error. */
export function isNoSnapshot(error: unknown): boolean {
  return error instanceof ApiProblem && error.code === 'no_snapshot'
}

export function isForbidden(error: unknown): boolean {
  return error instanceof ApiProblem && error.status === 403
}

/** Client errors and a missing snapshot are answers, not outages: retry only other server errors, twice. */
function retry(count: number, error: unknown): boolean {
  if (isNoSnapshot(error)) return false
  return !(error instanceof ApiProblem && error.status < 500) && count < 2
}

export const sourcesKeys = {
  sources: ['sources', 'list'] as const,
  snapshots: ['sources', 'snapshots'] as const,
  datasets: ['sources', 'datasets'] as const,
  quality: (datasetId: string) => ['sources', 'quality', datasetId] as const,
  runs: (filters: RunFilters) => ['sources', 'runs', filters] as const,
  run: (runId: string) => ['sources', 'run', runId] as const,
  documents: ['regulatory', 'documents'] as const,
  parameters: ['simulation', 'parameters'] as const,
  calibrations: ['calibration', 'runs'] as const,
}

export function useSources() {
  return useQuery({
    queryKey: sourcesKeys.sources,
    queryFn: () => getJson<SourceOut[]>('/api/v1/sources'),
    staleTime: 60_000,
    retry,
  })
}

export function useSnapshots() {
  return useQuery({
    queryKey: sourcesKeys.snapshots,
    queryFn: () => getJson<SnapshotOut[]>('/api/v1/sources/snapshots', { limit: 20 }),
    staleTime: 60_000,
    retry,
  })
}

export function useDatasets() {
  return useQuery({
    queryKey: sourcesKeys.datasets,
    queryFn: () => getJson<DatasetInventoryOut[]>('/api/v1/sources/datasets'),
    staleTime: 5 * 60_000,
    retry,
  })
}

export function useQuality(datasetId: string | null) {
  return useQuery({
    queryKey: sourcesKeys.quality(datasetId ?? ''),
    queryFn: () => getJson<DatasetQualityOut>(`/api/v1/sources/datasets/${encodeURIComponent(datasetId ?? '')}/quality`),
    enabled: datasetId !== null,
    staleTime: 5 * 60_000,
    retry,
  })
}

export function useRuns(filters: RunFilters) {
  return useQuery({
    queryKey: sourcesKeys.runs(filters),
    queryFn: () =>
      getJson<Page<IngestionRunOut>>('/api/v1/sources/runs', {
        source_id: filters.source ?? undefined,
        status: filters.status ?? undefined,
        limit: RUNS_PAGE_SIZE,
        offset: filters.offset,
      }),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    retry,
  })
}

export function useRun(runId: string | null) {
  return useQuery({
    queryKey: sourcesKeys.run(runId ?? ''),
    queryFn: () => getJson<IngestionRunDetail>(`/api/v1/sources/runs/${encodeURIComponent(runId ?? '')}`),
    enabled: runId !== null,
    staleTime: 60_000,
    retry,
  })
}

export function useDocuments() {
  return useQuery({
    queryKey: sourcesKeys.documents,
    queryFn: () => getJson<DocumentOut[]>('/api/v1/regulatory/documents'),
    staleTime: 10 * 60_000,
    retry,
  })
}

export function useParameters() {
  return useQuery({
    queryKey: sourcesKeys.parameters,
    queryFn: () => getJson<ParameterSetOut>('/api/v1/simulation/parameters'),
    staleTime: 10 * 60_000,
    retry,
  })
}

export function useCalibrations() {
  return useQuery({
    queryKey: sourcesKeys.calibrations,
    queryFn: () => getJson<Page<CalibrationRunOut>>('/api/v1/calibration/runs', { limit: 20, offset: 0 }),
    staleTime: 60_000,
    retry,
  })
}
