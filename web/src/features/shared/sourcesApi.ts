/**
 * Source freshness (GET /sources/freshness) and observation lineage (GET /sources/lineage), shared by the workspace
 * screens: every headline figure states how current its source is and links to the rows it rests on.
 */
import { useQueries, useQuery } from '@tanstack/react-query'
import { getJson } from '../../api/client'
import type { components } from '../../api/generated/openapi'

export type FreshnessOut = components['schemas']['FreshnessOut']
export type LineageOut = components['schemas']['LineageOut']

export const sourcesKeys = {
  freshness: ['sources', 'freshness'] as const,
  lineage: (datasetId: string, observationId: string) => ['sources', 'lineage', datasetId, observationId] as const,
}

export function useFreshness() {
  return useQuery({
    queryKey: sourcesKeys.freshness,
    queryFn: () => getJson<FreshnessOut[]>('/api/v1/sources/freshness'),
    staleTime: 5 * 60_000,
  })
}

/** The freshness of a dataset's source (surveillance datasets and sources share ids); undefined when unknown. */
export function freshnessOf(list: readonly FreshnessOut[] | undefined, datasetId: string | undefined): FreshnessOut | undefined {
  return datasetId ? list?.find((f) => f.source_id === datasetId) : undefined
}

/** Lineage of each observation (file, line, sha256, ingestion runs, raw row), fetched in parallel. */
export function useLineages(datasetId: string, observationIds: readonly string[]) {
  return useQueries({
    queries: observationIds.map((id) => ({
      queryKey: sourcesKeys.lineage(datasetId, id),
      queryFn: () => getJson<LineageOut>('/api/v1/sources/lineage', { dataset_id: datasetId, observation_id: id }),
      staleTime: 10 * 60_000,
    })),
  })
}
