/**
 * Hypotheses API (contract draft hypotheses.v1, /api/v1) and the case it belongs to (investigations module). Reads need
 * case membership or cases.read_all; writes need cases.edit and membership; a closed case answers 409 case_closed.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson, rawFetch } from '../../api/client'
import type { ExplanationOut } from '../../api/generated/contracts'
import type {
  AnalystEvidenceCreate,
  CounterfactualComparison,
  CounterfactualCompareRequest,
  CounterfactualSpec,
  EvaluationReview,
  EvidenceGraph,
  EvidenceItem,
  EvidenceRequest,
  EvidenceRequestReview,
  HypothesisDefinitionOut,
  HypothesisEvaluation,
  HypothesisMatrix,
  HypothesisRunOut,
  HypothesisRunSummary,
  MarketEvent,
  MarketEventSource,
  ObservedExpected,
  RecalculateRequest,
  RecommendedActions,
} from './contract.draft'

/** The fields of the investigations module's CaseDetail (contracts/investigations.py) this workspace reads. */
export interface CaseSignalRef {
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
  /** The case's scope (CaseSummary), set when it was opened from a product, period or district view. */
  dataset_id?: string | null
  product_key?: string | null
  region_id?: string | null
  period_start?: string | null
  period_end?: string | null
  /** The scope's sellers or district aggregates (CaseCreate.entity_ids, pending migration 0008); empty: the market. */
  entity_ids?: string[]
}

const V1 = '/api/v1'
const enc = encodeURIComponent

export const hypKeys = {
  case: (caseId: string) => ['cases', caseId] as const,
  events: (caseId: string) => ['hypotheses', caseId, 'events'] as const,
  matrix: (caseId: string, eventId: string, runId?: string) => ['hypotheses', caseId, 'matrix', eventId, runId ?? 'latest'] as const,
  runs: (caseId: string, eventId: string) => ['hypotheses', caseId, 'runs', eventId] as const,
  observedExpected: (caseId: string, eventId: string, runId: string | null) => ['hypotheses', caseId, 'observed-expected', eventId, runId] as const,
  graph: (caseId: string, runId: string) => ['hypotheses', caseId, 'graph', runId] as const,
  evaluation: (evaluationId: string) => ['hypotheses', 'evaluation', evaluationId] as const,
  actions: (caseId: string, runId: string) => ['hypotheses', caseId, 'actions', runId] as const,
  explanation: (id: string) => ['price-explanations', id] as const,
  registry: ['hypotheses', 'registry'] as const,
  all: (caseId: string) => ['hypotheses', caseId] as const,
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await rawFetch(path, { method: 'POST', body: JSON.stringify(body) })
  return (await response.json()) as T
}

export function useCase(caseId: string) {
  return useQuery({ queryKey: hypKeys.case(caseId), queryFn: () => getJson<CaseRef>(`${V1}/cases/${enc(caseId)}`) })
}

export function useMarketEvents(caseId: string) {
  return useQuery({ queryKey: hypKeys.events(caseId), queryFn: () => getJson<MarketEvent[]>(`${V1}/cases/${enc(caseId)}/market-events`) })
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
    queryFn: () => getJson<HypothesisRunSummary[]>(`${V1}/cases/${enc(caseId)}/hypothesis-runs`, { event_id: eventId }),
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

export function useAttachEvidence(caseId: string) {
  return useCaseMutation<AnalystEvidenceCreate, EvidenceItem>(caseId, () => `${V1}/cases/${enc(caseId)}/hypotheses/evidence`)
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
