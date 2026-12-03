/**
 * Current figures with proof (directive 05 item 7, decision 50): the public highlights and the evidence of each shown
 * number, from the server module `public` (contract server/src/xray/contracts/public.py). Nothing here invents or
 * re-formats a figure: a value is the API's `shown` string, and its proof comes from GET /public/evidence/{number_id}.
 */
import { useQuery } from '@tanstack/react-query'
import { getJson } from '../../api/client'
import type { PublicEvidence, PublicHighlight, PublicHighlights } from '../../api/generated/openapi'
import type { KpiTrend } from '../../design-system/layout'
import { formatDate } from '../../lib/format'

export type { PublicEvidence, PublicHighlight, PublicHighlights }

/** A highlight that is a shown number: it has an id for its evidence and the API's display string. */
export type ShownNumber = PublicHighlight & { number_id: string; shown: string }

export type HighlightKind = PublicHighlight['kind']

/** The strip's default order: the headline change, the CBU base rate, the official USD rate, one more weekly quote. */
export const STRIP_KINDS: readonly HighlightKind[] = ['headline', 'cbu_base_rate', 'usd_uzs', 'exchange_quote']

const STALE_MS = 5 * 60_000

export function useHighlights() {
  return useQuery({
    queryKey: ['public', 'highlights'],
    staleTime: STALE_MS,
    queryFn: () => getJson<PublicHighlights>('/api/v1/public/highlights'),
  })
}

const evidencePath = (numberId: string) => `/api/v1/public/evidence/${encodeURIComponent(numberId)}`

/** The evidence of one shown number: source files, the exact rows with their line numbers, formula and method. */
export function useEvidence(numberId: string) {
  return useQuery({
    queryKey: ['public', 'evidence', numberId],
    staleTime: STALE_MS,
    queryFn: () => getJson<PublicEvidence>(evidencePath(numberId)),
  })
}

/** The downloadable evidence pack (zip: rows.csv, sources.csv, method.json, README.txt). */
export const evidencePackUrl = (numberId: string) => `${evidencePath(numberId)}/pack`

export function isNumber(item: PublicHighlight): item is ShownNumber {
  return typeof item.number_id === 'string' && typeof item.shown === 'string'
}

/**
 * The numbers for the strip: current ones only, in the order of `kinds`, at most `limit`. A stale figure is left out,
 * not labelled (an old rate or quote in a strip of current figures would read as today's); with fewer current
 * figures the strip simply has fewer cells.
 */
export function stripNumbers(h: PublicHighlights | undefined, kinds: readonly HighlightKind[] = STRIP_KINDS, limit = 3): ShownNumber[] {
  const current = (h?.items ?? []).filter(isNumber).filter((i) => !i.stale)
  const picked: ShownNumber[] = []
  for (const kind of new Set(kinds)) {
    for (const item of current) if (item.kind === kind && picked.length < limit) picked.push(item)
  }
  return picked
}

/** The subject of an item: its title up to the first colon. */
export const subjectOf = (item: { title_uz: string }) => item.title_uz.split(':')[0]

function factValue(item: PublicHighlight, name: string) {
  return item.result.facts?.find((f) => f.name === name)?.value ?? null
}

/** "26.10–16.11.2026" within one year, else both dates in full. */
export function formatSpan(start: string, end: string): string {
  const a = formatDate(start)
  const b = formatDate(end)
  if (a === b) return b
  return a.slice(6) === b.slice(6) ? `${a.slice(0, 5)}–${b}` : `${a} – ${b}`
}

const CHANGE_KINDS: ReadonlySet<HighlightKind> = new Set(['headline', 'exchange_quote'])

/**
 * The trend of a change figure (a weekly quote's change over its comparison days): the direction is the sign the API
 * printed in `shown`, so the arrow always agrees with the figure, and the text is the two days compared, from the
 * item's own facts. Levels (the CBU rate, the USD rate) have no trend. Nothing is computed here.
 */
export function trendOf(item: ShownNumber): KpiTrend | undefined {
  if (!CHANGE_KINDS.has(item.kind)) return undefined
  const start = factValue(item, 'start_date')
  const end = factValue(item, 'end_date')
  if (typeof start !== 'string' || typeof end !== 'string') return undefined
  const sign = item.shown.trim().charAt(0)
  const direction = sign === '+' ? 'up' : sign === '−' || sign === '-' ? 'down' : 'flat'
  return { direction, text: formatSpan(start, end), tone: 'neutral' }
}

export function hostOf(url: string): string {
  try {
    return new URL(url).host
  } catch {
    return url
  }
}
