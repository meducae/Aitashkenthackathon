/**
 * Reads and writes for /chakana (Chakana narxlar): the retail analytics over the current snapshot (GET
 * /api/v1/retail/<kind>), the live collection runs and identity review (PostgreSQL), and the authorized export upload.
 * Every figure comes from modules/retail on the server; the client only formats.
 *
 * The retail router is not in the generated OpenAPI document yet (app_modules lists it at merge), so its models are
 * written here by hand from contracts/retail.py. Analytic results use the shared AnalyticResult type.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiProblem, getJson, rawFetch } from '../../../api/client'
import type { AnalyticResult } from '../../../api/generated/contracts'

export type { AnalyticResult }

export const RETAIL_DATASET = 'retail_authorized_export'
export const DEMO_DATASET = 'demo_retail'
export type RetailDataset = typeof RETAIL_DATASET | typeof DEMO_DATASET
export type ResultKind = 'overview' | 'products' | 'history' | 'availability' | 'promotions' | 'identity' | 'substitutes'

export interface RowError {
  line: number
  code: string
  message_uz: string
}

export interface RetailRun {
  id: string
  source_id: string
  dataset_id: string
  retailer_id: string | null
  origin: 'upload' | 'collector' | 'demo'
  file_name: string | null
  file_sha256: string | null
  run_date: string | null
  status: 'complete' | 'partial' | 'failed'
  listing_complete: boolean
  expected_items: number | null
  collected_items: number
  rejected_rows: number
  schema_changed: boolean
  failure_reason: string | null
  errors: RowError[]
  submitted_by: string | null
  created_at: string
}

export interface LinkDecision {
  decision: 'confirm' | 'reject'
  reason: string
  decided_by: string
  decided_at: string
}

export interface IdentityLink {
  id: string
  source_product_id: string
  relation: string
  target_kind: 'gtin' | 'catalogue_product' | 'source_product'
  target_id: string
  product_id: string | null
  norm_unit: string | null
  method: string
  score: number | null
  evidence: Record<string, unknown>
  status: 'proposed' | 'confirmed' | 'rejected'
  history: LinkDecision[]
  created_at: string
}

export interface SourceProduct {
  id: string
  source_id: string
  retailer_id: string
  source_sku: string
  gtin: string | null
  gtin_status: string
  brand: string | null
  product_name: string
  name_script: string
  package_quantity: string | null
  package_unit: string | null
  norm_unit: string | null
  relation: string
  product_id: string | null
  identity_id: string | null
  links: IdentityLink[]
  first_seen: string | null
  last_seen: string | null
}

export interface ReviewItem {
  product: SourceProduct
  candidates: IdentityLink[]
  why_uz: string
}

export interface ReviewQueue {
  items: ReviewItem[]
  total: number
  note_uz: string
}

export interface MethodPrecision {
  method: string
  reviewed: number
  confirmed: number
  rejected: number
  precision: number | null
  ci_low: number | null
  ci_high: number | null
  note_uz: string
}

export interface Precision {
  methods: MethodPrecision[]
  note_uz: string
}

export interface ContractColumn {
  name: string
  required: boolean
  type: string
  description_uz: string
  values: string[]
}

export interface RetailContract {
  format_version: string
  encoding: string
  columns: ContractColumn[]
  rules_uz: string[]
}

export interface CatalogueProduct {
  product_id: string
  uz: string
  ru: string
  group: string
}

export interface Page<T> {
  items: T[]
  total: number | null
  limit: number
  offset: number
}

const BASE = '/api/v1/retail'

export function isForbidden(error: unknown): boolean {
  return error instanceof ApiProblem && error.status === 403
}

/** Client errors are answers, not outages: retry only server errors, twice. */
function retry(count: number, error: unknown): boolean {
  return !(error instanceof ApiProblem && error.status < 500) && count < 2
}

export const retailKeys = {
  all: ['retail'] as const,
  result: (kind: ResultKind, params: Record<string, string | undefined>) => ['retail', 'result', kind, params] as const,
  runs: ['retail', 'runs'] as const,
  review: ['retail', 'review'] as const,
  precision: ['retail', 'precision'] as const,
  contract: ['retail', 'contract'] as const,
  catalogue: ['retail', 'catalogue'] as const,
}

/** One retail analytics result over the current snapshot. `params` must include `dataset_id`. */
export function useRetailResult(
  kind: ResultKind,
  params: { dataset_id: RetailDataset } & Record<string, string | undefined>,
  enabled = true,
) {
  return useQuery({
    queryKey: retailKeys.result(kind, params),
    queryFn: () => getJson<AnalyticResult>(`${BASE}/${kind}`, params),
    enabled,
    staleTime: 60_000,
    retry,
  })
}

export function useRuns(enabled: boolean) {
  return useQuery({
    queryKey: retailKeys.runs,
    queryFn: () => getJson<Page<RetailRun>>(`${BASE}/runs`, { limit: 50 }),
    enabled,
    staleTime: 15_000,
    retry,
  })
}

export function useReviewQueue(enabled: boolean) {
  return useQuery({
    queryKey: retailKeys.review,
    queryFn: () => getJson<ReviewQueue>(`${BASE}/review`, { limit: 50 }),
    enabled,
    staleTime: 15_000,
    retry,
  })
}

export function usePrecision(enabled: boolean) {
  return useQuery({
    queryKey: retailKeys.precision,
    queryFn: () => getJson<Precision>(`${BASE}/precision`),
    enabled,
    staleTime: 15_000,
    retry,
  })
}

export function useContract(enabled: boolean) {
  return useQuery({
    queryKey: retailKeys.contract,
    queryFn: () => getJson<RetailContract>(`${BASE}/contract`),
    enabled,
    staleTime: Infinity,
    retry,
  })
}

/** The one product catalogue (xray-data's), for a manual link. */
export function useCatalogue(enabled: boolean) {
  return useQuery({
    queryKey: retailKeys.catalogue,
    queryFn: () => getJson<CatalogueProduct[]>(`${BASE}/catalogue`),
    enabled,
    staleTime: Infinity,
    retry,
  })
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await rawFetch(path, { method: 'POST', body: JSON.stringify(body) })
  return (await response.json()) as T
}

/** Confirm or reject a proposed link; the live queue and precision refresh. */
export function useDecide() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, decision, reason }: { id: string; decision: 'confirm' | 'reject'; reason: string }) =>
      postJson<IdentityLink>(`${BASE}/links/${encodeURIComponent(id)}/decision`, { decision, reason }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: retailKeys.review })
      void client.invalidateQueries({ queryKey: retailKeys.precision })
    },
  })
}

/** An analyst's link to a catalogue product when no proposal fits. */
export function useManualLink() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { source_product_id: string; product_id: string; reason: string }) =>
      postJson<IdentityLink>(`${BASE}/links`, body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: retailKeys.review })
      void client.invalidateQueries({ queryKey: retailKeys.precision })
    },
  })
}

export interface UploadIn {
  file: File
  retailerId: string
  runDate: string
  listingComplete: boolean
}

/** Uploads one retailer's export (retail_export v1). A file the server cannot use is still stored as a failed run. */
export function useUpload() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ file, retailerId, runDate, listingComplete }: UploadIn) => {
      const form = new FormData()
      form.append('file', file)
      form.append('retailer_id', retailerId)
      form.append('run_date', runDate)
      form.append('listing_complete', String(listingComplete))
      const response = await rawFetch(`${BASE}/uploads`, { method: 'POST', body: form })
      return (await response.json()) as RetailRun
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: retailKeys.runs })
      void client.invalidateQueries({ queryKey: retailKeys.review })
    },
  })
}
