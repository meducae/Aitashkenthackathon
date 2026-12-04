/**
 * Reads of Korxonalar va Market DNA (/korxonalar): the observed datasets (GET /observations/datasets), the units of a
 * dataset with their own price rows (GET /market-dna/units), one unit's decision history on the current snapshot
 * (GET /market-dna/decision-history, directive 06 frame 4) and its latest DNA profiles (GET /market-dna/{entity_id}).
 * Every figure on the screens comes from these responses; the client only formats.
 */
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiProblem, getJson, rawFetch } from '../../api/client'
import type { components } from '../../api/generated/openapi'

type Schemas = components['schemas']
export type ObservationDatasetOut = Schemas['ObservationDatasetOut']
export type AnalyticResult = Schemas['AnalyticResult']
export type DecisionHistoryOut = Schemas['DecisionHistoryOut']
export type PriceDecision = Schemas['PriceDecision']
export type ParallelMove = Schemas['ParallelMove']
export type DocumentedEvent = Schemas['DocumentedEvent']
export type DecisionRow = Schemas['DecisionRow']
export type DnaProfileOut = Schemas['DnaProfileOut']
export type DnaParameterOut = Schemas['DnaParameterOut']
export type HistoryPeriod = Schemas['HistoryPeriod']
export type ObservationProductKey = Schemas['ObservationProductKey']
export type ExplanationOut = Schemas['ExplanationOut']
export type ExplanationSummaryOut = Schemas['ExplanationSummaryOut']
export type ExplanationRequest = Schemas['ExplanationRequest']

export interface HistoryQuery {
  dataset_id: string
  entity_id: string
  product_key: string
  price_type: string | null
  as_of?: string | null // only the rows known by then (a terminal replay frame)
}

export interface ParametersQuery {
  dataset_id: string
  entity_id: string
  product_key: string
  price_type: string | null
  as_of: string | null
}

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

export const dnaKeys = {
  datasets: ['observations', 'datasets'] as const,
  units: (datasetId: string, productKey: string | null) => ['market-dna', 'units', datasetId, productKey] as const,
  history: (q: HistoryQuery) => ['market-dna', 'decision-history', q] as const,
  profiles: (entityId: string, datasetId: string) => ['market-dna', 'profiles', entityId, datasetId] as const,
  explanation: (id: string) => ['price-explanations', id] as const,
  storedExplanations: (datasetId: string) => ['price-explanations', 'list', datasetId] as const,
  parameters: (q: ParametersQuery) => ['market-dna', 'parameters', q] as const,
}

export function useObservationDatasets() {
  return useQuery({
    queryKey: dnaKeys.datasets,
    queryFn: () => getJson<ObservationDatasetOut[]>('/api/v1/observations/datasets'),
    staleTime: 5 * 60_000,
    retry,
  })
}

export function useUnits(datasetId: string | null, productKey: string | null) {
  return useQuery({
    queryKey: dnaKeys.units(datasetId ?? '', productKey),
    queryFn: () =>
      getJson<AnalyticResult>('/api/v1/market-dna/units', { dataset_id: datasetId, product_key: productKey }),
    enabled: Boolean(datasetId),
    retry,
  })
}

/** Enabled only with a query: the page withholds it until the dataset's class is known to suit the mode. */
export function useDecisionHistory(query: HistoryQuery | null) {
  return useQuery({
    queryKey: dnaKeys.history(query ?? { dataset_id: '', entity_id: '', product_key: '', price_type: null }),
    queryFn: () => getJson<DecisionHistoryOut>('/api/v1/market-dna/decision-history', { ...query }),
    enabled: query !== null,
    retry,
  })
}

export function useEntityProfiles(entityId: string | undefined, datasetId: string | null, allowed: boolean) {
  return useQuery({
    queryKey: dnaKeys.profiles(entityId ?? '', datasetId ?? ''),
    queryFn: () =>
      getJson<DnaProfileOut[]>(`/api/v1/market-dna/${encodeURIComponent(entityId ?? '')}`, { dataset_id: datasetId }),
    enabled: Boolean(entityId && datasetId) && allowed,
    retry,
  })
}

/** A stored explanation run (GET /price-explanations/{id}); runs are append-only, so the answer never changes. */
export function useExplanation(id: string | undefined) {
  return useQuery({
    queryKey: dnaKeys.explanation(id ?? ''),
    queryFn: () => getJson<ExplanationOut>(`/api/v1/price-explanations/${encodeURIComponent(id ?? '')}`),
    enabled: Boolean(id),
    staleTime: Infinity,
    retry,
  })
}

/** GET /price-explanations: each dataset's stored runs, newest first (read-only, market.read). */
export function useStoredExplanations(datasetIds: readonly string[]) {
  return useQueries({
    queries: datasetIds.map((datasetId) => ({
      queryKey: dnaKeys.storedExplanations(datasetId),
      queryFn: () =>
        getJson<{ items: ExplanationSummaryOut[]; total: number | null }>(
          `/api/v1/price-explanations?${new URLSearchParams({ dataset_id: datasetId, limit: '10' })}`,
        ),
      retry,
    })),
  })
}

/** POST /price-explanations: computes and stores one run on the current snapshot (market.read). */
export function useCreateExplanation() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (body: ExplanationRequest) => {
      const response = await rawFetch('/api/v1/price-explanations', { method: 'POST', body: JSON.stringify(body) })
      return (await response.json()) as ExplanationOut
    },
    onSuccess: (run) => client.setQueryData(dnaKeys.explanation(run.id), run),
  })
}

/** The unit's stored DNA parameter set known by `as_of` (GET /market-dna/parameters, decision 42); a 404 means none. */
export function useParameterSet(query: ParametersQuery | null) {
  return useQuery({
    queryKey: dnaKeys.parameters(query ?? { dataset_id: '', entity_id: '', product_key: '', price_type: null, as_of: null }),
    queryFn: () => getJson<DnaProfileOut>('/api/v1/market-dna/parameters', { ...query }),
    enabled: query !== null,
    retry,
  })
}

export function isNotFound(error: unknown): boolean {
  return error instanceof ApiProblem && error.status === 404
}
