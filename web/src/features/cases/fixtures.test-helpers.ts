/** API replies for the investigation screen tests (shapes of contracts/investigations.py). */
import { vi } from 'vitest'
import type { CaseDetail, CaseSignalOut, CaseSummary, EvidenceOut, NoteOut, UserRef } from './types'

export const ME: UserRef = { id: 'u-1', username: 'analitik', display_name: 'Analitik Bir' }
export const REVIEWER: UserRef = { id: 'u-2', username: 'nazorat', display_name: 'Nazorat Ikki' }

export const SIGNAL: CaseSignalOut = {
  signal_key: 'uzex_monitoring|E7|sugar~1|executed',
  signal_id: 's-1',
  snapshot_id: 'snp_1',
  title: 'Shakar narxi 12 kunda 18% oshdi',
  kind: 'sudden_price_increase',
  linked_at: '2026-12-01T09:00:00Z',
  data_class: 'synthetic_evaluation',
  dataset_id: 'uzex_registry_sample',
  engine: 'uzex_daily_surveillance',
  priority_tier: 'high',
  product_key: 'sugar~1',
  entity_id: 'E7',
  price_type: 'executed',
  period_start: '2025-03-03',
  period_end: '2025-03-14',
}

export const EVIDENCE: EvidenceOut = {
  id: 'ev-1',
  kind: 'analysis_result',
  data_class: 'synthetic_evaluation',
  title: 'Narx sinxronligi',
  description: null,
  content_sha256: 'a'.repeat(64),
  snapshot_id: 'snp_1',
  media_type: 'application/json',
  created_by: ME,
  created_at: '2026-12-01T10:00:00Z',
}

export const NOTES: NoteOut[] = [
  {
    id: 'n-1',
    kind: 'note',
    body: 'Birinchi izoh.',
    factor: null,
    factor_status: null,
    supersedes_id: null,
    created_by: ME,
    created_at: '2026-12-01T10:05:00Z',
  },
  {
    id: 'n-2',
    kind: 'note',
    body: 'Tuzatilgan izoh.',
    factor: null,
    factor_status: null,
    supersedes_id: 'n-1',
    created_by: ME,
    created_at: '2026-12-01T10:06:00Z',
  },
]

export const ASSESSMENT: CaseSummary['priority_assessment'] = {
  tier: 'high',
  rule_version: '1',
  reasons: ['1-qoida: 1 ta signal yuqori darajada (Keskin narx o‘sishi).'],
  contributors: [
    {
      engine: 'uzex_daily_surveillance',
      signal_id: 's-1',
      signal_key: 'uzex_monitoring|E7|sugar~1|executed',
      kind: 'sudden_price_increase',
      tier: 'high',
      data_class: 'synthetic_evaluation',
      period_start: '2025-03-03',
      period_end: '2025-03-14',
      reason: 'Shakar narxi 12 kunda 18% oshdi — change_pct 18 (chegara 5)',
    },
  ],
  reliability: ['Ma’lumot sinfi: Sintetik baholash — usul sinovi uchun; bozor narxi yoki xulosa sifatida talqin qilinmaydi.'],
  note: 'Daraja tekshiruv navbatini tartiblaydi; u qoidabuzarlik ehtimoli emas.',
}

export const SUMMARY: CaseSummary = {
  id: 'c-1',
  number: 'TK-2026-0001',
  title: 'Shakar narxi o‘sishi',
  status: 'in_review',
  priority: 'high',
  product_key: 'sugar~1',
  region_id: null,
  demo: false,
  lead: ME,
  signal_count: 1,
  evidence_count: 1,
  updated_at: '2026-12-01T10:06:00Z',
  created_at: '2026-12-01T09:00:00Z',
  priority_assessment: ASSESSMENT,
}

export const DETAIL: CaseDetail = {
  ...SUMMARY,
  summary: 'Signal bo‘yicha tekshiruv.',
  dataset_id: 'uzex_registry_sample',
  period_start: '2025-03-03',
  period_end: '2025-03-14',
  outcome_rationale: null,
  closed_at: null,
  members: [{ user: ME, role: 'lead', added_at: '2026-12-01T09:00:00Z' }],
  signals: [SIGNAL],
  data_classes: ['synthetic_evaluation'],
  evidence: [EVIDENCE],
  notes: NOTES,
  allowed_transitions: ['awaiting_evidence'],
  permissions: ['edit'],
}

export type Reply = { status?: number; body: unknown }

export function problem(status: number, code: string, detail: string): Reply {
  return { status, body: { type: `https://xray.local/problems/${code}`, title: code, status, detail, code } }
}

export interface Call {
  method: string
  url: URL
  body: unknown
}

/** Stub fetch: `routes` maps "METHOD /path" (or "/path" for GET) to a reply or a function of the call. */
export function stubApi(routes: Record<string, Reply | ((call: Call) => Reply)>): Call[] {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init: RequestInit = {}) => {
      const url = new URL(input, 'http://localhost')
      const method = (init.method ?? 'GET').toUpperCase()
      const call = { method, url, body: typeof init.body === 'string' ? JSON.parse(init.body) : init.body }
      calls.push(call)
      const route = routes[`${method} ${url.pathname}`] ?? (method === 'GET' ? routes[url.pathname] : undefined)
      const reply = typeof route === 'function' ? route(call) : (route ?? problem(404, 'not_found', url.pathname))
      const status = reply.status ?? 200
      return new Response(JSON.stringify(reply.body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}
