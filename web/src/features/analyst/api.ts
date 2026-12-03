/** Queries and commands of /api/v1/analyst (contracts/analyst.py). Stored results are immutable: cached forever. */
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson, rawFetch } from '../../api/client'
import type { ObservationDatasetOut, SessionDetail, StoredResult } from '../../api/generated/contracts'
import type { AnalystContext, AnalystStatus, PageSessionSummary, ResolvedContext, RunOut, SessionOut, Suggestion } from '../../api/generated/openapi'
import { downloadFile } from '../shared/download'
import { contextQuery } from './context'

export const BASE = '/api/v1/analyst'

export const analystKeys = {
  all: ['analyst'] as const,
  sessions: (q: string) => ['analyst', 'sessions', q] as const,
  session: (id: string) => ['analyst', 'session', id] as const,
  result: (id: string) => ['analyst', 'result', id] as const,
  status: ['analyst', 'status'] as const,
  suggestions: ['analyst', 'suggestions'] as const,
  context: (query: string) => ['analyst', 'context', query] as const,
  datasets: ['analyst', 'datasets'] as const,
}

export function useAnalystStatus() {
  return useQuery({ queryKey: analystKeys.status, queryFn: () => getJson<AnalystStatus>(`${BASE}/status`), staleTime: 60_000 })
}

export function useSuggestions(enabled = true) {
  return useQuery({
    queryKey: analystKeys.suggestions,
    queryFn: () => getJson<Suggestion[]>(`${BASE}/suggestions`),
    staleTime: 5 * 60_000,
    enabled,
  })
}

/** A view's selection as the server resolved it (directive 11 §17); refused selections come back as problems. */
export function useResolvedContext(context: AnalystContext | null) {
  const query = context ? contextQuery(context) : ''
  return useQuery({
    queryKey: analystKeys.context(query),
    queryFn: () => getJson<ResolvedContext>(`${BASE}/context?${query}`),
    enabled: context !== null,
    staleTime: 60_000,
    retry: false,
  })
}

/** The snapshot's observation datasets: the names of a session's scope (its dataset and products). */
export function useObservationDatasets(enabled: boolean) {
  return useQuery({
    queryKey: analystKeys.datasets,
    queryFn: () => getJson<ObservationDatasetOut[]>('/api/v1/observations/datasets'),
    staleTime: 5 * 60_000,
    enabled,
  })
}

export function useSessions(q: string) {
  return useQuery({
    queryKey: analystKeys.sessions(q),
    queryFn: () => getJson<PageSessionSummary>(`${BASE}/sessions`, { q: q.trim() || undefined, limit: 50 }),
    placeholderData: (previous) => previous,
  })
}

export function useSession(id: string | undefined) {
  return useQuery({
    queryKey: analystKeys.session(id ?? ''),
    queryFn: () => getJson<SessionDetail>(`${BASE}/sessions/${encodeURIComponent(id ?? '')}`),
    enabled: Boolean(id),
  })
}

export function useStoredResult(id: string | null | undefined) {
  return useQuery({
    queryKey: analystKeys.result(id ?? ''),
    queryFn: () => getJson<StoredResult>(`${BASE}/results/${encodeURIComponent(id ?? '')}`),
    enabled: Boolean(id),
    staleTime: Infinity,
    gcTime: 30 * 60_000,
  })
}

export function useStoredResults(ids: readonly string[]) {
  return useQueries({
    queries: ids.map((id) => ({
      queryKey: analystKeys.result(id),
      queryFn: () => getJson<StoredResult>(`${BASE}/results/${encodeURIComponent(id)}`),
      staleTime: Infinity,
      gcTime: 30 * 60_000,
    })),
  })
}

async function sendJson<T>(path: string, method: string, body?: unknown): Promise<T | null> {
  const response = await rawFetch(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })
  return response.status === 204 ? null : ((await response.json()) as T)
}

export function useCreateSession() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => sendJson<SessionOut>(`${BASE}/sessions`, 'POST', {}),
    onSuccess: () => client.invalidateQueries({ queryKey: ['analyst', 'sessions'] }),
  })
}

export function useDeleteSession() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => sendJson<null>(`${BASE}/sessions/${encodeURIComponent(id)}`, 'DELETE'),
    onSuccess: () => client.invalidateQueries({ queryKey: ['analyst', 'sessions'] }),
  })
}

export function cancelRun(runId: string): Promise<RunOut | null> {
  return sendJson<RunOut>(`${BASE}/runs/${encodeURIComponent(runId)}/cancel`, 'POST')
}

export type ExportFormat = 'json' | 'csv' | 'html'

export function exportRun(runId: string, format: ExportFormat): Promise<string> {
  return downloadFile(`${BASE}/runs/${encodeURIComponent(runId)}/export?format=${format}`, `ai-tahlil.${format}`)
}
