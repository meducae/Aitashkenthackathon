/**
 * Hypotheses API (contract hypotheses.v1, /api/v1; types generated from the server's models) and the case it belongs to (investigations module). Reads need
 * case membership or cases.read_all; writes need cases.edit and membership; a closed case answers 409 case_closed.
 */
import { useMemo } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useDatasets as useSourceDatasets } from '../sources/api'
import { ApiProblem, getJson, rawFetch } from '../../api/client'
import type { ReplayLike } from './blocks/types'
import type { AnalystEvidenceCreate, AnalystEvidenceOut, AnalystEvidenceWithdraw, CounterfactualCompareRequest, CounterfactualComparison, CounterfactualSpec, EvaluationReview, EvidenceGraph, EvidenceRequest, EvidenceRequestReview, ExplanationOut, HypothesisDefinitionOut, HypothesisEvaluation, HypothesisMatrix, HypothesisRunOut, HypothesisRunSummary, MarketEvent, MarketEventSource, ObservedExpected, RecalculateRequest, RecommendedActions } from '../../api/generated/contracts'

/** A paged list (core.schemas.Page). */
interface Page<T> {
  items: T[]
  total?: number | null
  limit: number
  offset: number
}

/** A case attachment as the investigations module returns it (EvidenceOut); the server computes its sha256. */
export interface CaseAttachment {
  id: string
  kind: string
  data_class: string
  title: string
  content_sha256: string
  media_type: string | null
  created_at: string
}

/** The fields of the investigations module's CaseDetail (contracts/investigations.py) this workspace reads. */
interface CaseSignalRef {
  signal_key: string
  signal_id: string
  title: string
  kind: string
  data_class: string
  dataset_id: string
  engine: string
  product_key: string | null
  period_start: string
  period_end: string
}

export interface CaseRef {
  id: string
  number: string
  title: string
  status: 'open' | 'in_review' | 'awaiting_evidence' | 'escalated' | 'closed_no_action' | 'closed_referred'
  data_classes: string[]
  signals: CaseSignalRef[]
  /** What the current user may do on this case: edit, assign, decide, export. */
  permissions: string[]
  /** The case's evidence, uploaded attachments among them (an analyst record references one). */
  evidence?: CaseAttachment[]
  /** The case's scope (CaseSummary), set when it was opened from a product, period or district view. */
  dataset_id?: string | null
  product_key?: string | null
  region_id?: string | null
  period_start?: string | null
  period_end?: string | null
  /** The scope's sellers or district aggregates (CaseCreate.entity_ids); empty: the market. */
  entity_ids?: string[]
  /** The area an aggregate covers, opaque text on the server (marketId.ts checks it before it is used). */
  market_id?: string | null
}

const V1 = '/api/v1'
const enc = encodeURIComponent

const hypKeys = {
  case: (caseId: string) => ['cases', caseId] as const,
  events: (caseId: string) => ['hypotheses', caseId, 'events'] as const,
  matrix: (caseId: string, eventId: string, runId?: string) => ['hypotheses', caseId, 'matrix', eventId, runId ?? 'latest'] as const,
  runs: (caseId: string, eventId: string) => ['hypotheses', caseId, 'runs', eventId] as const,
  observedExpected: (caseId: string, eventId: string, runId: string | null) => ['hypotheses', caseId, 'observed-expected', eventId, runId] as const,
  graph: (caseId: string, runId: string) => ['hypotheses', caseId, 'graph', runId] as const,
  evaluation: (evaluationId: string) => ['hypotheses', 'evaluation', evaluationId] as const,
  actions: (caseId: string, runId: string) => ['hypotheses', caseId, 'actions', runId] as const,
  records: (caseId: string) => ['hypotheses', caseId, 'records'] as const,
  explanation: (id: string) => ['price-explanations', id] as const,
  registry: ['hypotheses', 'registry'] as const,
  all: (caseId: string) => ['hypotheses', caseId] as const,
}

/**
 * True when the request reached the server but no route answered it: the hypotheses API, or one of its endpoints, is
 * not deployed on this server yet. FastAPI answers an unknown path with the framework's own 404 (title and detail
 * "Not Found"); the module's own not-found problems carry an Uzbek detail or their own code (case_not_found, …), so
 * they are never mistaken for it. A 405 is not counted: it can only come from a wrong method on a deployed path, a
 * client bug that must stay visible.
 */
export function isServiceMissing(error: unknown): boolean {
  if (!(error instanceof ApiProblem)) return false
  return error.status === 404 && error.code === 'not_found' && error.body.detail === 'Not Found'
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await rawFetch(path, { method: 'POST', body: JSON.stringify(body) })
  return (await response.json()) as T
}

/** The replay query: one dataset's product and price type over a period (without dates the server's last 60 trading days). */
export interface ReplayRequest {
  dataset_id: string
  product_key: string
  price_type: string
  from: string | null
  to: string | null
}

/** Market replay from xray-surveillance's GET /surveillance/replay (signals.read); `null` asks for nothing. */
export function useReplay(request: ReplayRequest | null) {
  return useQuery({
    queryKey: ['surveillance', 'replay', request] as const,
    queryFn: () =>
      getJson<ReplayLike>(`${V1}/surveillance/replay`, {
        dataset_id: request?.dataset_id,
        product_key: request?.product_key,
        price_type: request?.price_type,
        date_from: request?.from,
        date_to: request?.to,
      }),
    enabled: request !== null,
  })
}

export function useCase(caseId: string) {
  return useQuery({ queryKey: hypKeys.case(caseId), queryFn: () => getJson<CaseRef>(`${V1}/cases/${enc(caseId)}`) })
}

export function useMarketEvents(caseId: string) {
  return useQuery({ queryKey: hypKeys.events(caseId), queryFn: async () => (await getJson<Page<MarketEvent>>(`${V1}/cases/${enc(caseId)}/market-events`, { limit: 100 })).items })
}

export function useMatrix(caseId: string, eventId: string | null, runId?: string) {
  return useQuery({
    queryKey: hypKeys.matrix(caseId, eventId ?? '', runId),
    queryFn: () => getJson<HypothesisMatrix>(`${V1}/cases/${enc(caseId)}/hypotheses`, { event_id: eventId, run_id: runId }),
    enabled: Boolean(eventId),
  })
}

export function useRuns(caseId: string, eventId: string | null) {
  return useQuery({
    queryKey: hypKeys.runs(caseId, eventId ?? ''),
    queryFn: async () => (await getJson<Page<HypothesisRunSummary>>(`${V1}/cases/${enc(caseId)}/hypothesis-runs`, { event_id: eventId, limit: 100 })).items,
    enabled: Boolean(eventId),
  })
}

export function useObservedExpected(caseId: string, eventId: string, runId: string | null, enabled = true) {
  return useQuery({
    enabled,
    queryKey: hypKeys.observedExpected(caseId, eventId, runId),
    queryFn: () => getJson<ObservedExpected>(`${V1}/cases/${enc(caseId)}/market-events/${enc(eventId)}/observed-expected`, { run_id: runId }),
  })
}

export function useEvidenceGraph(caseId: string, runId: string | null) {
  return useQuery({
    queryKey: hypKeys.graph(caseId, runId ?? ''),
    queryFn: () => getJson<EvidenceGraph>(`${V1}/cases/${enc(caseId)}/evidence-graph`, { run_id: runId }),
    enabled: Boolean(runId),
  })
}

export function useEvaluation(evaluationId: string | null) {
  return useQuery({
    queryKey: hypKeys.evaluation(evaluationId ?? ''),
    queryFn: () => getJson<HypothesisEvaluation>(`${V1}/hypothesis-evaluations/${enc(evaluationId ?? '')}`),
    enabled: Boolean(evaluationId),
  })
}

export function useRecommendedActions(caseId: string, runId: string | null) {
  return useQuery({
    queryKey: hypKeys.actions(caseId, runId ?? ''),
    queryFn: () => getJson<RecommendedActions>(`${V1}/cases/${enc(caseId)}/recommended-actions`, { run_id: runId }),
    enabled: Boolean(runId),
  })
}

/** The versioned registry (market.read): titles, mechanisms and which mechanisms the simulator can reproduce. */
export function useRegistry() {
  return useQuery({ queryKey: hypKeys.registry, queryFn: () => getJson<HypothesisDefinitionOut[]>(`${V1}/hypotheses/registry`), staleTime: 30 * 60_000 })
}

export function useExplanation(id: string | null) {
  return useQuery({
    queryKey: hypKeys.explanation(id ?? ''),
    queryFn: () => getJson<ExplanationOut>(`${V1}/price-explanations/${enc(id ?? '')}`),
    enabled: Boolean(id),
    staleTime: 10 * 60_000,
  })
}

/** Mutations of one case; each refreshes the case's hypothesis reads (runs are append-only, so nothing is patched locally). */
function useCaseMutation<TBody, TOut>(caseId: string, path: (body: TBody) => string, payload: (body: TBody) => unknown = (b) => b) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: TBody) => postJson<TOut>(path(body), payload(body)),
    onSuccess: () => client.invalidateQueries({ queryKey: hypKeys.all(caseId) }),
  })
}

export function useCreateEvent(caseId: string) {
  return useCaseMutation<MarketEventSource, MarketEvent>(caseId, () => `${V1}/cases/${enc(caseId)}/market-events`)
}

export function useEvaluate(caseId: string) {
  return useCaseMutation<{ event_id: string }, HypothesisRunOut>(caseId, () => `${V1}/cases/${enc(caseId)}/hypotheses/evaluate`)
}

export function useRecalculate(caseId: string) {
  return useCaseMutation<RecalculateRequest, HypothesisRunOut>(caseId, () => `${V1}/cases/${enc(caseId)}/hypotheses/recalculate`)
}

export function useReviewRequest(caseId: string) {
  return useCaseMutation<EvidenceRequestReview & { request_id: string }, EvidenceRequest>(
    caseId,
    (b) => `${V1}/evidence-requests/${enc(b.request_id)}/review`,
    // EvidenceRequestReview is strict (extra fields are rejected): the id travels in the path only.
    (b): EvidenceRequestReview => ({ to: b.to, note: b.note, evidence_id: b.evidence_id }),
  )
}

export function useReviewEvaluation(caseId: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ evaluation_id, ...body }: EvaluationReview & { evaluation_id: string }) =>
      postJson<HypothesisEvaluation>(`${V1}/hypothesis-evaluations/${enc(evaluation_id)}/review`, body),
    onSuccess: (out) => {
      client.setQueryData(hypKeys.evaluation(out.evaluation_id), out)
      return client.invalidateQueries({ queryKey: hypKeys.all(caseId) })
    },
  })
}

/** The case's analyst records, newest first, with their status (active, superseded, withdrawn). */
export function useRecords(caseId: string) {
  return useQuery({
    queryKey: hypKeys.records(caseId),
    queryFn: async () => (await getJson<Page<AnalystEvidenceOut>>(`${V1}/cases/${enc(caseId)}/hypothesis-records`, { limit: 100 })).items,
  })
}

/** Uploads a document as case evidence (POST /cases/{id}/attachments, multipart); the case's evidence list refreshes. */
export function useUploadAttachment(caseId: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ file, title, data_class }: { file: File; title: string; data_class: string }) => {
      const form = new FormData()
      form.set('file', file)
      form.set('title', title)
      form.set('data_class', data_class)
      const response = await rawFetch(`${V1}/cases/${enc(caseId)}/attachments`, { method: 'POST', body: form })
      return (await response.json()) as CaseAttachment
    },
    onSuccess: () => client.invalidateQueries({ queryKey: hypKeys.case(caseId) }),
  })
}

/** An authorized record referencing case attachment evidence; it enters the next run of the hypotheses it names. */
export function useCreateRecord(caseId: string) {
  return useCaseMutation<AnalystEvidenceCreate, AnalystEvidenceOut>(caseId, () => `${V1}/cases/${enc(caseId)}/hypothesis-records`)
}

export function useWithdrawRecord(caseId: string) {
  return useCaseMutation<AnalystEvidenceWithdraw & { record_id: string }, AnalystEvidenceOut>(
    caseId,
    (b) => `${V1}/hypothesis-records/${enc(b.record_id)}/withdraw`,
    (b): AnalystEvidenceWithdraw => ({ reason: b.reason }),
  )
}

export function useCounterfactualSpec() {
  return useMutation({
    mutationFn: (evaluationId: string) => postJson<CounterfactualSpec>(`${V1}/hypothesis-evaluations/${enc(evaluationId)}/counterfactual`, {}),
  })
}

export function useCounterfactualCompare() {
  return useMutation({
    mutationFn: ({ evaluation_id, ...body }: CounterfactualCompareRequest & { evaluation_id: string }) =>
      postJson<CounterfactualComparison>(`${V1}/hypothesis-evaluations/${enc(evaluation_id)}/counterfactual/compare`, body),
  })
}

export const reportPath = (caseId: string, runId: string) => `${V1}/cases/${enc(caseId)}/hypotheses/report?run_id=${enc(runId)}`

/** Dataset labels from the sources catalogue (GET /sources/datasets), by dataset id; empty while unknown or refused. */
export function useDatasetLabels(): ReadonlyMap<string, string> {
  const q = useSourceDatasets()
  return useMemo(() => new Map((q.data ?? []).map((d) => [d.dataset_id, d.label])), [q.data])
}
