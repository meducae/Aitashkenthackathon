/** Economic factor series for the Monitoring Center (contracts/observations.py, GET /observations/factors). */
import { useQuery } from '@tanstack/react-query'
import { rawFetch } from '../../api/client'
import type { AnalyticResult, FactorSeriesRequest } from '../../api/generated/contracts'

export function useFactor(request: FactorSeriesRequest) {
  return useQuery({
    queryKey: ['observations', 'factors', request] as const,
    queryFn: async ({ signal }) => {
      const qs = new URLSearchParams(
        Object.entries(request)
          .filter(([, v]) => v !== null && v !== undefined)
          .map(([k, v]) => [k, String(v)]),
      )
      const response = await rawFetch(`/api/v1/observations/factors?${qs}`, { signal })
      return (await response.json()) as AnalyticResult
    },
    staleTime: 10 * 60_000,
  })
}
