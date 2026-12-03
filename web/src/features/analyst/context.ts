// Contextual access to the analyst (directive 11 §17). A view opens /ai-analyst with its selection as terminal state
// keys (decision 62) plus `ask=<kind>`; the page reads them back into an AnalystContext, which the server resolves
// before any question. A value that does not parse is dropped, never substituted (the terminal state rule).
// Kept free of React and the analyst page so other views can import openAnalyst without loading the feature.

import type { AnalystContext } from '../../api/generated/openapi'

export type ContextKind = AnalystContext['kind']

export const CONTEXT_KINDS: readonly ContextKind[] = [
  'price_movement',
  'product',
  'region',
  'increase_episode',
  'dna_profile',
  'simulation_run',
]

const ID = /^[\p{L}\p{N}_.~:-]{1,120}$/u
const RANGES = ['1W', '1M', '3M', '6M', '1Y', 'ALL'] as const
const DATE = /^\d{4}-\d{2}-\d{2}$/

// terminal state key -> AnalystContext field, with the check a value must pass
const KEYS: readonly { key: string; field: keyof AnalystContext; ok: (v: string) => boolean }[] = [
  { key: 'dataset_id', field: 'dataset_id', ok: (v) => ID.test(v) },
  { key: 'product_key', field: 'product_key', ok: (v) => ID.test(v) },
  { key: 'price_type', field: 'price_type', ok: (v) => ID.test(v) },
  { key: 'region', field: 'region', ok: (v) => /^\d{4}$/.test(v) },
  { key: 'district', field: 'district', ok: (v) => /^\d{7}$/.test(v) },
  { key: 'entity', field: 'entity', ok: (v) => ID.test(v) },
  { key: 'event', field: 'event', ok: (v) => v.length <= 300 && /^(episode|signal|event):[\p{L}\p{N}_.~:-]+$/u.test(v) },
  { key: 'run', field: 'run', ok: (v) => ID.test(v) },
  { key: 'range', field: 'range', ok: (v) => (RANGES as readonly string[]).includes(v) },
  { key: 'from', field: 'date_from', ok: (v) => DATE.test(v) && !Number.isNaN(Date.parse(v)) },
  { key: 'to', field: 'date_to', ok: (v) => DATE.test(v) && !Number.isNaN(Date.parse(v)) },
]

/** The context a view handed over in the URL, or null when there is none (no or an unknown `ask`). */
export function contextFromSearch(params: URLSearchParams): AnalystContext | null {
  const kind = params.get('ask')
  if (!kind || !(CONTEXT_KINDS as readonly string[]).includes(kind)) return null
  const context: Record<string, string> = { kind }
  for (const { key, field, ok } of KEYS) {
    const value = params.get(key)
    if (value !== null && ok(value)) context[field] = value
  }
  return context as unknown as AnalystContext
}

/** Search parameters naming this context with the terminal keys. */
export function contextSearch(context: AnalystContext): URLSearchParams {
  const params = new URLSearchParams({ ask: context.kind })
  for (const { key, field } of KEYS) {
    const value = context[field]
    if (typeof value === 'string' && value) params.set(key, value)
  }
  return params
}

/** The link a view uses to ask the analyst about its selection (directive 11 §17). */
export function openAnalyst(context: AnalystContext): string {
  return `/ai-analyst?${contextSearch(context).toString()}`
}

/** The same search without the analyst's marker: the terminal keys stay, the context chip goes. */
export function withoutContext(params: URLSearchParams): URLSearchParams {
  const next = new URLSearchParams(params)
  next.delete('ask')
  return next
}

/** The API's query for GET /analyst/context (dates under their API names). */
export function contextQuery(context: AnalystContext): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(context)) {
    if (typeof value === 'string' && value) query.set(key, value)
  }
  return query.toString()
}
