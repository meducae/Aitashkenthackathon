/**
 * Reads and writes for /cheklar (Fiskal cheklar): the two receipt paths and their real counts, receipts and their
 * detail, the integrity summary, the MXIK mapping, and the public receipt check (link parse, analyst transcription,
 * review decision). Every figure comes from /api/v1/fiscal (modules/fiscal); the client only formats.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiProblem, getJson, rawFetch } from '../../api/client'
import type { AnalyticResult } from '../../api/generated/contracts'
import type { components } from '../../api/generated/openapi'

type Schemas = components['schemas']
export type FiscalSourceOut = Schemas['FiscalSourceOut']
export type ReceiptSummary = Schemas['ReceiptSummary']
export type ReceiptDetail = Schemas['ReceiptDetailOut']
export type ReceiptLinkOut = Schemas['ReceiptLinkOut']
export type ReceiptCheckIn = Schemas['ReceiptCheckIn']
export type ReceiptCheckOut = Schemas['ReceiptCheckOut']
export type ManualLineIn = Schemas['ManualLineIn']
export type MxikOut = Schemas['MxikOut']
export type ReviewDecision = Schemas['ReviewDecision']
export type { AnalyticResult }

export type SourceId = 'soliq_receipt_check' | 'soliq_fiscal'

export interface Page<T> {
  items: T[]
  total: number | null
  limit: number
  offset: number
}

export const RECEIPTS_PAGE_SIZE = 25
const BASE = '/api/v1/fiscal'

export function isForbidden(error: unknown): boolean {
  return error instanceof ApiProblem && error.status === 403
}

/** Client errors are answers, not outages: retry only server errors, twice. */
function retry(count: number, error: unknown): boolean {
  return !(error instanceof ApiProblem && error.status < 500) && count < 2
}

export const fiscalKeys = {
  all: ['fiscal'] as const,
  sources: ['fiscal', 'sources'] as const,
  receipts: (source: SourceId, state: string | null, offset: number) =>
    ['fiscal', 'receipts', source, state, offset] as const,
  receipt: (id: string) => ['fiscal', 'receipt', id] as const,
  integrity: (source: SourceId) => ['fiscal', 'integrity', source] as const,
  mxik: ['fiscal', 'mxik'] as const,
  result: (kind: FiscalResultKind, datasetId: string) => ['fiscal', 'result', kind, datasetId] as const,
}

export function useFiscalSources() {
  return useQuery({
    queryKey: fiscalKeys.sources,
    queryFn: () => getJson<FiscalSourceOut[]>(`${BASE}/sources`),
    staleTime: 30_000,
    retry,
  })
}

export function useReceipts(source: SourceId, state: string | null, offset: number) {
  return useQuery({
    queryKey: fiscalKeys.receipts(source, state, offset),
    queryFn: () =>
      getJson<Page<ReceiptSummary>>(`${BASE}/receipts`, {
        source_id: source,
        state: state ?? undefined,
        limit: RECEIPTS_PAGE_SIZE,
        offset,
      }),
    // keep the previous page only within the same source: never show one data class's rows under the other's tab
    placeholderData: (previous, previousQuery) => (previousQuery?.queryKey[2] === source ? previous : undefined),
    staleTime: 15_000,
    retry,
  })
}

export function useReceipt(id: string | null) {
  return useQuery({
    queryKey: fiscalKeys.receipt(id ?? ''),
    queryFn: () => getJson<ReceiptDetail>(`${BASE}/receipts/${encodeURIComponent(id ?? '')}`),
    enabled: id !== null,
    staleTime: 15_000,
    retry,
  })
}

export function useIntegrity(source: SourceId) {
  return useQuery({
    queryKey: fiscalKeys.integrity(source),
    queryFn: () => getJson<AnalyticResult>(`${BASE}/integrity/summary`, { source_id: source }),
    staleTime: 15_000,
    retry,
  })
}

export function useMxik() {
  return useQuery({
    queryKey: fiscalKeys.mxik,
    queryFn: () => getJson<MxikOut>(`${BASE}/mxik`),
    staleTime: 60_000,
    retry,
  })
}

/** Snapshot analytics over one receipt dataset (modules/fiscal/analytics): daily series, sampling coverage, exclusion impact. */
export type FiscalResultKind = 'series' | 'sampling' | 'impact'

export function useFiscalResult(kind: FiscalResultKind, datasetId: string, enabled = true) {
  return useQuery({
    queryKey: fiscalKeys.result(kind, datasetId),
    queryFn: () => getJson<AnalyticResult>(`${BASE}/${kind}`, { dataset_id: datasetId }),
    enabled,
    staleTime: 60_000,
    retry,
  })
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await rawFetch(path, { method: 'POST', body: JSON.stringify(body) })
  return (await response.json()) as T
}

/** Parses the QR link on the server (never fetched there): identity, issue time, and whether it was already sent. */
export function useParseLink() {
  return useMutation({
    mutationFn: (url: string) => postJson<ReceiptLinkOut>(`${BASE}/receipt-checks/link`, { url }),
  })
}

export function useSubmitReceipt() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: ReceiptCheckIn) => postJson<ReceiptCheckOut>(`${BASE}/receipt-checks`, body),
    onSuccess: () => client.invalidateQueries({ queryKey: fiscalKeys.all }),
  })
}

export function useReview(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: ReviewDecision) =>
      postJson<ReceiptDetail>(`${BASE}/receipts/${encodeURIComponent(id)}/review`, body),
    onSuccess: (detail) => {
      client.setQueryData(fiscalKeys.receipt(id), detail)
      return client.invalidateQueries({ queryKey: fiscalKeys.all })
    },
  })
}
