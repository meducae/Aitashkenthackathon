/**
 * Reads and writes for /cheklar (Fiskal cheklar): the two receipt paths and their real counts, receipts and their
 * detail, the integrity summary, the MXIK mapping, and the public receipt check (link parse, analyst transcription,
 * review decision). Every figure comes from /api/v1/fiscal (modules/fiscal); the client only formats.
 *
 * Namuna ma’lumot (decision 53): while a path holds no receipts the page shows the synthetic sample of GET
 * /fiscal/demo (class synthetic_evaluation, computed by the real integrity engine and analytics on the server). The
 * same hooks serve it under the view source `demo_fiscal`: one cached request, read through `select`, so the ledger,
 * inspector, integrity and price bands work on it unchanged and never mix it with a real path's queries.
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
export type FiscalDemoOut = Schemas['FiscalDemoOut']
export type { AnalyticResult }

export type SourceId = 'soliq_receipt_check' | 'soliq_fiscal'
/** The synthetic sample's source and dataset id (modules/fiscal/demo.py). */
export const DEMO_SOURCE = 'demo_fiscal'
export const DEMO_DATASET = 'demo_fiscal'
/** What a workspace view reads: a real path, or the synthetic sample. */
export type ViewSource = SourceId | typeof DEMO_SOURCE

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
  demo: ['fiscal', 'demo'] as const,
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

const getDemo = () => getJson<FiscalDemoOut>(`${BASE}/demo`)

/** The synthetic sample, read through `select`. Deterministic on the server, so it is fetched once per session. */
function useDemo<T>(enabled: boolean, select: (demo: FiscalDemoOut) => T) {
  return useQuery({ queryKey: fiscalKeys.demo, queryFn: getDemo, enabled, select, staleTime: Infinity, retry })
}

export function useFiscalDemo(enabled: boolean) {
  return useDemo(enabled, (d) => d)
}

/** One ledger page of the sample: the same filter and order as GET /fiscal/receipts (newest first). */
export function demoPage(demo: FiscalDemoOut, state: string | null, offset: number): Page<ReceiptSummary> {
  const items = state ? demo.receipts.filter((r) => r.reliability_state === state) : demo.receipts
  return { items: items.slice(offset, offset + RECEIPTS_PAGE_SIZE), total: items.length, limit: RECEIPTS_PAGE_SIZE, offset }
}

export function useReceipts(view: ViewSource, state: string | null, offset: number) {
  const isDemo = view === DEMO_SOURCE
  const source: SourceId = isDemo ? 'soliq_receipt_check' : view
  const demo = useDemo(isDemo, (d) => demoPage(d, state, offset))
  const live = useQuery({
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
    enabled: !isDemo,
    staleTime: 15_000,
    retry,
  })
  return isDemo ? demo : live
}

/** A receipt's detail; in the sample, `null` when the id is not one of its receipts. */
export function useReceipt(id: string | null, isDemo = false) {
  const demo = useDemo(isDemo && id !== null, (d): ReceiptDetail | null => d.receipts.find((r) => r.id === id) ?? null)
  const live = useQuery<ReceiptDetail | null>({
    queryKey: fiscalKeys.receipt(id ?? ''),
    queryFn: () => getJson<ReceiptDetail>(`${BASE}/receipts/${encodeURIComponent(id ?? '')}`),
    enabled: !isDemo && id !== null,
    staleTime: 15_000,
    retry,
  })
  return isDemo ? demo : live
}

export function useIntegrity(view: ViewSource, enabled = true) {
  const isDemo = view === DEMO_SOURCE
  const demo = useDemo(isDemo && enabled, (d) => d.integrity)
  const live = useQuery({
    queryKey: fiscalKeys.integrity(isDemo ? 'soliq_receipt_check' : view),
    queryFn: () => getJson<AnalyticResult>(`${BASE}/integrity/summary`, { source_id: view }),
    enabled: enabled && !isDemo,
    staleTime: 15_000,
    retry,
  })
  return isDemo ? demo : live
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
  const isDemo = datasetId === DEMO_DATASET
  const demo = useDemo(isDemo && enabled, (d) => d[kind])
  const live = useQuery({
    queryKey: fiscalKeys.result(kind, datasetId),
    queryFn: () => getJson<AnalyticResult>(`${BASE}/${kind}`, { dataset_id: datasetId }),
    enabled: enabled && !isDemo,
    staleTime: 60_000,
    retry,
  })
  return isDemo ? demo : live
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
