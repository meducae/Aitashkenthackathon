/**
 * The landing's data: the public endpoints (server module `public`, contract server/src/xray/contracts/public.py) and
 * pure readers over their AnalyticResult tables. Nothing here invents or formats a shown number: a figure with a
 * `number_id` is printed as the API's `shown` string, and its evidence comes from GET /public/evidence/{number_id}.
 * A reader returns null or an empty list when the result does not carry what a section needs, and the section is then
 * not rendered.
 */
import { useContext } from 'react'
import { QueryClientContext, useQuery } from '@tanstack/react-query'
import { getJson, rawFetch } from '../../api/client'
import { formatDate } from '../../lib/format'
import type {
  AnalyticResult,
  PublicEvidence,
  PublicHighlight,
  PublicHighlights,
  PublicRegistryCoverage,
  PublicSimulationTeaser,
} from '../../api/generated/openapi'

export type { PublicEvidence, PublicHighlight, PublicHighlights, PublicRegistryCoverage, PublicSimulationTeaser }

const STALE = 5 * 60_000

/** The landing reads data only inside the app's QueryClientProvider (the intro tests render the bare page). */
export function useHasQueryClient(): boolean {
  return useContext(QueryClientContext) !== undefined
}

export function useHighlights() {
  return useQuery({
    queryKey: ['public', 'highlights'],
    staleTime: STALE,
    queryFn: () => getJson<PublicHighlights>('/api/v1/public/highlights'),
  })
}

export function useRegistryCoverage() {
  return useQuery({
    queryKey: ['public', 'registry-coverage'],
    staleTime: STALE,
    queryFn: () => getJson<PublicRegistryCoverage>('/api/v1/public/registry-coverage'),
  })
}

/** null when no calibrated simulation run exists (204). */
export function useSimulationTeaser() {
  return useQuery({
    queryKey: ['public', 'simulation-teaser'],
    staleTime: STALE,
    queryFn: async (): Promise<PublicSimulationTeaser | null> => {
      const response = await rawFetch('/api/v1/public/simulation-teaser')
      return response.status === 204 ? null : ((await response.json()) as PublicSimulationTeaser)
    },
  })
}

const evidencePath = (numberId: string) => `/api/v1/public/evidence/${encodeURIComponent(numberId)}`

/** The evidence of one shown number: source files, the exact rows with their line numbers, formula and method. */
export function useEvidence(numberId: string | null) {
  return useQuery({
    queryKey: ['public', 'evidence', numberId],
    staleTime: STALE,
    enabled: numberId !== null,
    queryFn: () => getJson<PublicEvidence>(evidencePath(numberId as string)),
  })
}

/** The downloadable evidence pack (zip: rows.csv, sources.csv, method.json, README.txt). */
export const evidencePackUrl = (numberId: string) => `${evidencePath(numberId)}/pack`

/** The page anchor that opens a number's evidence in the evidence section (see EvidenceSection). */
export const EVIDENCE_HASH = '#isbot:'
export const evidenceHref = (numberId: string) => `${EVIDENCE_HASH}${numberId}`

/** A shown number: an item with its id and the API's display string. */
export function isNumber(item: PublicHighlight): item is PublicHighlight & { number_id: string; shown: string } {
  return typeof item.number_id === 'string' && typeof item.shown === 'string'
}

/**
 * The numbers the landing shows: current ones, and stale exchange quotes labelled as such. A stale headline or a stale
 * official rate is not shown (an old rate would read as today's).
 */
export function shownNumbers(h: PublicHighlights | undefined): (PublicHighlight & { number_id: string; shown: string })[] {
  return (h?.items ?? []).filter(isNumber).filter((i) => !i.stale || i.kind === 'exchange_quote')
}

/** The subject of an item: its title up to the first colon. */
export const subjectOf = (item: { title_uz: string }) => item.title_uz.split(':')[0]

export function limitationsOf(item: PublicHighlight): string[] {
  return item.result.quality?.limitations ?? []
}

/** "26.10–16.11.2026" within one year, else both dates in full. */
export function formatSpan(start: string, end: string): string {
  const a = formatDate(start)
  const b = formatDate(end)
  if (a === b) return b
  return a.slice(6) === b.slice(6) ? `${a.slice(0, 5)}–${b}` : `${a} – ${b}`
}

export function itemOf(h: PublicHighlights | undefined, kind: PublicHighlight['kind']): PublicHighlight | undefined {
  return h?.items.find((i) => i.kind === kind)
}

export function itemsOf(h: PublicHighlights | undefined, kind: PublicHighlight['kind']): PublicHighlight[] {
  return h?.items.filter((i) => i.kind === kind) ?? []
}

/** A row of a `series` table as an object keyed by column name. */
export type SeriesRow = Record<string, string | number | null>

export function seriesRows(result: AnalyticResult): SeriesRow[] {
  const table = result.tables?.find((t) => t.name === 'series')
  if (!table) return []
  const names = table.columns.map((c) => c.name)
  return table.rows.map((r) => Object.fromEntries(names.map((n, i) => [n, (r[i] ?? null) as string | number | null])))
}

export function columnUnit(result: AnalyticResult, column: string): string | null {
  const table = result.tables?.find((t) => t.name === 'series')
  return table?.columns.find((c) => c.name === column)?.unit ?? null
}

export const num = (v: string | number | null | undefined): number | null =>
  v === null || v === undefined || v === '' ? null : Number(v)

/** Rows of a range series that carry both bounds (days with observations). */
export function rangeDays(result: AnalyticResult): SeriesRow[] {
  return seriesRows(result).filter((r) => r.value_min !== null && r.value_max !== null && Number(r.observations ?? 0) > 0)
}

export function factValue(result: AnalyticResult, name: string): string | number | boolean | null {
  return result.facts?.find((f) => f.name === name)?.value ?? null
}

export interface StoryStep {
  index: number
  period: string
  min: string
  max: string
  sellers: number
  kind: 'start' | 'compare_start' | 'compare_end' | 'end'
}

/** A history series' comparison (the API chose the days: the same seller set at both ends), from its own facts. */
export interface Comparison {
  start: string
  end: string
  sellers: number
  changePct: number | null
}

export function comparisonOf(item: PublicHighlight | undefined): Comparison | null {
  if (!item) return null
  const start = factValue(item.result, 'start_date')
  const end = factValue(item.result, 'end_date')
  const sellers = factValue(item.result, 'sellers')
  const change = factValue(item.result, 'change_pct')
  if (typeof start !== 'string' || typeof end !== 'string' || typeof sellers !== 'number') return null
  return { start, end, sellers, changePct: typeof change === 'number' ? change : null }
}

/**
 * The beats of the price story, read from the series: its first day, the series' comparison days when the API
 * gave them (start, if later than the first day, and end), and the series' last day when it is not the comparison end.
 */
export function storySteps(result: AnalyticResult, compare: Comparison | null = null): StoryStep[] {
  const days = rangeDays(result)
  if (days.length < 2) return []
  const at = (i: number, kind: StoryStep['kind']): StoryStep => ({
    index: i,
    period: String(days[i].period),
    min: String(days[i].value_min),
    max: String(days[i].value_max),
    sellers: Number(days[i].entities ?? 0),
    kind,
  })
  const find = (period: string) => days.findIndex((d) => String(d.period) === period)
  const from = compare ? find(compare.start) : -1
  const to = compare ? find(compare.end) : -1
  const last = days.length - 1
  const steps = [at(0, 'start')]
  if (from >= 0 && to > from) {
    if (from > 0) steps.push(at(from, 'compare_start'))
    steps.push(at(to, 'compare_end'))
    if (to !== last) steps.push(at(last, 'end'))
  } else {
    steps.push(at(last, 'end'))
  }
  return steps
}

export function hostOf(url: string): string {
  try {
    return new URL(url).host
  } catch {
    return url
  }
}
