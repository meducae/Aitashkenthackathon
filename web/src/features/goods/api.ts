/** Regulatory registry API calls for /tovarlar (contracts/regulatory.py, permission market.read). */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { rawFetch } from '../../api/client'
import type {
  AnalyticResult,
  DocumentOut,
  EntryOut,
  ObservationDatasetOut,
  ObservationSeriesRequest,
  ReferenceRateOut,
  RegistryId,
  RegistryOut,
  RequirementOut,
} from './model'

const BASE = '/api/v1/regulatory'
const OBSERVATIONS = '/api/v1/observations'

async function getJson<T>(path: string, query: Record<string, string | null | undefined>, signal: AbortSignal): Promise<T> {
  const qs = new URLSearchParams(Object.entries(query).filter((e): e is [string, string] => Boolean(e[1]))).toString()
  const response = await rawFetch(qs ? `${path}?${qs}` : path, { signal })
  return (await response.json()) as T
}

export const regulatoryKeys = {
  registries: (asOf: string | null) => ['regulatory', 'registries', asOf] as const,
  entries: (registryId: RegistryId | null, asOf: string | null) => ['regulatory', 'entries', registryId, asOf] as const,
  documents: ['regulatory', 'documents'] as const,
  requirements: ['regulatory', 'requirements'] as const,
  rates: (rateId: string) => ['regulatory', 'reference-rates', rateId] as const,
  datasets: (productId: string) => ['observations', 'datasets', productId] as const,
  series: (q: ObservationSeriesRequest) => ['observations', 'series', q] as const,
}

/** Rate id of the Central Bank base rate (the threshold of Nizom point 3). */
export const CBU_BASE_RATE = 'cbu_base_rate'

export function useRegistries(asOf: string | null) {
  return useQuery({
    queryKey: regulatoryKeys.registries(asOf),
    queryFn: ({ signal }) => getJson<RegistryOut[]>(`${BASE}/registries`, { as_of: asOf }, signal),
    placeholderData: keepPreviousData,
    staleTime: 10 * 60_000,
  })
}

/** Entries in force on `asOf` (today when null); `registryId` null lists both registries. */
export function useEntries(registryId: RegistryId | null, asOf: string | null, enabled = true) {
  return useQuery({
    queryKey: regulatoryKeys.entries(registryId, asOf),
    queryFn: ({ signal }) => getJson<EntryOut[]>(`${BASE}/products`, { registry_id: registryId, as_of: asOf }, signal),
    placeholderData: keepPreviousData,
    staleTime: 10 * 60_000,
    enabled,
  })
}

export function useDocuments() {
  return useQuery({
    queryKey: regulatoryKeys.documents,
    queryFn: ({ signal }) => getJson<DocumentOut[]>(`${BASE}/documents`, {}, signal),
    staleTime: 10 * 60_000,
  })
}

export function useRequirements() {
  return useQuery({
    queryKey: regulatoryKeys.requirements,
    queryFn: ({ signal }) => getJson<RequirementOut[]>(`${BASE}/requirements`, {}, signal),
    staleTime: 10 * 60_000,
  })
}

export function useReferenceRates(rateId: string, enabled = true) {
  return useQuery({
    queryKey: regulatoryKeys.rates(rateId),
    queryFn: ({ signal }) => getJson<ReferenceRateOut[]>(`${BASE}/reference-rates`, { rate_id: rateId }, signal),
    staleTime: 10 * 60_000,
    enabled,
  })
}

/** Datasets of the current snapshot that observe a registry-level product, with their price types and frequency. */
export function useObservationDatasets(productId: string) {
  return useQuery({
    queryKey: regulatoryKeys.datasets(productId),
    queryFn: ({ signal }) =>
      getJson<ObservationDatasetOut[]>(`${OBSERVATIONS}/datasets`, { product_id: productId }, signal),
    staleTime: 5 * 60_000,
  })
}

/** One observed series (one dataset, product key, price type, frequency and class). */
export function useObservationSeries(q: ObservationSeriesRequest | null) {
  return useQuery({
    queryKey: regulatoryKeys.series(q ?? { dataset_id: '', price_type: '' }),
    queryFn: ({ signal }) =>
      getJson<AnalyticResult>(
        `${OBSERVATIONS}/series`,
        { dataset_id: q!.dataset_id, product_key: q!.product_key, product_id: q!.product_id, price_type: q!.price_type, freq: q!.freq, date_from: q!.date_from, date_to: q!.date_to },
        signal,
      ),
    placeholderData: keepPreviousData,
    enabled: q !== null,
    staleTime: 5 * 60_000,
  })
}
