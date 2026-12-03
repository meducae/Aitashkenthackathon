import { useQuery } from '@tanstack/react-query'
import { getJson } from '../../api/client'
import type { MethodOut } from '../../api/generated/openapi'

export type { MethodOut }

/** Every analysis method with its definition, thresholds and version (GET /analysis/methods: metadata from code). */
export function useMethods() {
  return useQuery({
    queryKey: ['analysis', 'methods'],
    queryFn: () => getJson<MethodOut[]>('/api/v1/analysis/methods'),
    staleTime: 10 * 60_000,
  })
}

type ParamValue = unknown

/** One parameter as written in code ("k = 3.5"); nested values compactly as JSON. Never re-rounded or localised. */
export function formatParam(name: string, value: ParamValue): string {
  const shown = value === null || typeof value !== 'object' ? String(value) : JSON.stringify(value)
  return `${name} = ${shown}`
}

export function paramsLine(params: Record<string, ParamValue>): string {
  return Object.entries(params)
    .map(([name, value]) => formatParam(name, value))
    .join(', ')
}
