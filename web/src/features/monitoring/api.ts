/**
 * Command center reads (/monitoring): economic factor series, regional prices, dataset freshness and the number of
 * open cases. Every figure is a service's; these hooks only fetch.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ApiProblem, getJson, rawFetch } from '../../api/client'
import type { AnalyticResult, FactorSeriesRequest, ObservationDatasetOut } from '../../api/generated/contracts'
import type { components, DataFreshnessOut } from '../../api/generated/openapi'
import { OPEN_CASE_STATUSES } from '../uzex/api'
import type { QueueEvent, SurveillanceScope } from './model'

/** The service's answers for a snapshot that holds no observed series of the factor (e.g. an empty database). */
const NO_FACTOR_DATA = new Set(['no_observed_factor_source', 'unknown_factor'])

/** A factor series, or null when the current snapshot has no observed data for it: the panel shows its labelled
 * empty state instead of an error, and the request is not retried. */
export function useFactor(request: FactorSeriesRequest) {
  return useQuery({
    queryKey: ['observations', 'factors', request] as const,
    queryFn: async ({ signal }): Promise<AnalyticResult | null> => {
      const qs = new URLSearchParams(
        Object.entries(request)
          .filter(([, v]) => v !== null && v !== undefined)
          .map(([k, v]) => [k, String(v)]),
      )
      try {
        const response = await rawFetch(`/api/v1/observations/factors?${qs}`, { signal })
        return (await response.json()) as AnalyticResult
      } catch (error) {
        if (error instanceof ApiProblem && NO_FACTOR_DATA.has(error.code)) return null
        throw error
      }
    },
    staleTime: 10 * 60_000,
  })
}

/** Every observed price dataset of the current snapshot with its products and price types (GET /observations/datasets). */
export function useObservationCatalogue() {
  return useQuery({
    queryKey: ['observations', 'datasets', 'all'] as const,
    queryFn: () => getJson<ObservationDatasetOut[]>('/api/v1/observations/datasets'),
    staleTime: 5 * 60_000,
  })
}

export interface RegionsRequest {
  dataset_id: string
  product_key: string
  price_type: string
}

/** One period of one series across the regions (GET /observations/regions): value, previous value and change per region. */
export function useRegions(request: RegionsRequest | null) {
  return useQuery({
    queryKey: ['observations', 'regions', request] as const,
    queryFn: () => getJson<AnalyticResult>('/api/v1/observations/regions', { ...request }),
    enabled: request !== null,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  })
}

export interface EventsRequest {
  dataset_id: string
  scope: SurveillanceScope
  status: 'open' | 'ongoing'
  /** The product family (the part before «~»); absent: every product of the scope. */
  product_id?: string
  limit: number
}

/** The investigation queue (GET /surveillance/events): one event per contract and window, its members and signals. */
export function useSurveillanceEvents(request: EventsRequest | null) {
  return useQuery({
    queryKey: ['surveillance', 'events', request] as const,
    queryFn: () => getJson<{ items: QueueEvent[]; total: number }>('/api/v1/surveillance/events', { ...request }),
    enabled: request !== null,
    staleTime: 60_000,
  })
}

/** The scope's counts (GET /surveillance/summary): each with its label and unit (event or row), the scope and its basis. */
export function useSurveillanceSummary(request: { dataset_id: string; scope: SurveillanceScope } | null) {
  return useQuery({
    queryKey: ['surveillance', 'summary', request] as const,
    queryFn: () => getJson<components['schemas']['SurveillanceSummary']>('/api/v1/surveillance/summary', { ...request }),
    enabled: request !== null,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  })
}

/** Exchange contracts ranked on one comparable window, the dataset's last two trading days (GET /surveillance/movers). */
export function useSurveillanceMovers(request: { dataset_id: string; scope: SurveillanceScope; limit: number } | null) {
  return useQuery({
    queryKey: ['surveillance', 'movers', request] as const,
    queryFn: () => getJson<components['schemas']['SurveillanceMovers']>('/api/v1/surveillance/movers', { ...request }),
    enabled: request !== null,
    staleTime: 60_000,
  })
}

/** How fresh each dataset of the current snapshot is, per data class (GET /sources/data-freshness; sources.read). */
export function useDataFreshness(enabled: boolean) {
  return useQuery({
    queryKey: ['sources', 'data-freshness'] as const,
    queryFn: () => getJson<DataFreshnessOut>('/api/v1/sources/data-freshness'),
    enabled,
    staleTime: 5 * 60_000,
  })
}

/**
 * The open cases the user may see (GET /cases over the open statuses): the page total, and the cases themselves so the
 * figure can say how many come from the organizer's sample (each case's `demo`). One page holds the server's maximum.
 */
export function useOpenCaseCount(enabled: boolean) {
  return useQuery({
    queryKey: ['cases', 'open-count'] as const,
    queryFn: () =>
      getJson<{ total: number; items?: { demo: boolean }[] }>('/api/v1/cases', { status: [...OPEN_CASE_STATUSES], limit: 200 }),
    enabled,
    staleTime: 60_000,
  })
}
