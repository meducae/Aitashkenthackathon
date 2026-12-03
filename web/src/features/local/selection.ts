/**
 * The one selection of the local markets workspace: product key, observed period, region and district (by SOATO code).
 * It lives in the URL, so the maps, the date strip, the tables, the chart and the evidence sheet all read the same value
 * and a copied link reopens the same observation. The level shown follows from it (`levels.ts`). Exported for other
 * screens that open a district observation.
 */
import { useCallback, useLayoutEffect, useMemo, useRef } from 'react'
import { useSearchParams } from 'react-router'

export interface LocalSelection {
  productKey: string | null
  /** ISO date of an observed period start; null = the latest observed period. */
  period: string | null
  /** SOATO code of the region shown (4 digits); null = the district's own region, or the republic without a district. */
  region: string | null
  /** SOATO code of the selected district; null = none selected. */
  soato: string | null
  /** The workspace's synthetic evaluation mode (?eval=1): its label stays on this screen too. */
  synthetic: boolean
}

export const SELECTION_PARAMS = {
  productKey: 'mahsulot',
  period: 'davr',
  region: 'viloyat',
  soato: 'tuman',
  synthetic: 'eval',
} as const

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const REGION = /^\d{4}$/
/** A district's SOATO code: 7 digits (all 206 narx.stat.uz district codes; the terminal state's `district`). */
const DISTRICT = /^\d{7}$/
const KEY = /^[\w.:~-]{1,120}$/

/** An ISO date that names a real calendar day (2026-02-30 and 2026-13-45 do not). */
export function isCalendarDay(value: string): boolean {
  if (!ISO_DATE.test(value)) return false
  const time = Date.parse(`${value}T00:00:00Z`)
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value
}

const CHECKS = {
  productKey: (v: string) => KEY.test(v),
  period: isCalendarDay,
  region: (v: string) => REGION.test(v),
  soato: (v: string) => DISTRICT.test(v),
} as const

function valid(value: string | null, ok: (v: string) => boolean): string | null {
  return value && ok(value) ? value : null
}

export function parseLocalSelection(params: URLSearchParams): LocalSelection {
  return {
    productKey: valid(params.get(SELECTION_PARAMS.productKey), CHECKS.productKey),
    period: valid(params.get(SELECTION_PARAMS.period), CHECKS.period),
    region: valid(params.get(SELECTION_PARAMS.region), CHECKS.region),
    soato: valid(params.get(SELECTION_PARAMS.soato), CHECKS.soato),
    synthetic: params.get(SELECTION_PARAMS.synthetic) === '1',
  }
}

const REJECTABLE = ['productKey', 'period', 'region', 'soato'] as const

/** Link values that failed validation, verbatim: shown back to the user, never sent to a service. */
export interface RejectedSelection {
  productKey: string | null
  period: string | null
  region: string | null
  soato: string | null
}

export function rejectedParams(params: URLSearchParams): RejectedSelection {
  const rejected = (name: keyof RejectedSelection) => {
    const value = params.get(SELECTION_PARAMS[name])
    return value && !CHECKS[name](value) ? value : null
  }
  return { productKey: rejected('productKey'), period: rejected('period'), region: rejected('region'), soato: rejected('soato') }
}

/** The link of a selection. `kept` writes back, verbatim, a rejected link value where the selection has none. */
export function toLocalParams(selection: LocalSelection, kept?: RejectedSelection): URLSearchParams {
  const out = new URLSearchParams()
  for (const name of REJECTABLE) {
    const value = selection[name] ?? kept?.[name]
    if (value) out.set(SELECTION_PARAMS[name], value)
  }
  if (selection.synthetic) out.set(SELECTION_PARAMS.synthetic, '1')
  return out
}

/** Link to a district observation (for other screens). */
export function localHref(selection: Partial<LocalSelection>): string {
  const qs = toLocalParams({ productKey: null, period: null, region: null, soato: null, synthetic: false, ...selection }).toString()
  return qs ? `/hududlar?${qs}` : '/hududlar'
}

/** The requested period when it was observed, else the latest observed period. */
export function resolvePeriod(requested: string | null, periods: readonly string[]): string | null {
  if (requested && periods.includes(requested)) return requested
  return periods.at(-1) ?? null
}

/** The observed period `delta` steps away (clamped); unobserved days are never stepped into. */
export function stepPeriod(periods: readonly string[], current: string | null, delta: number): string | null {
  if (periods.length === 0) return null
  const index = current ? periods.indexOf(current) : periods.length - 1
  const from = index < 0 ? periods.length - 1 : index
  return periods[Math.max(0, Math.min(periods.length - 1, from + delta))]
}

/**
 * The selection, its updater, and the link values that failed validation (so the page can say so instead of quietly
 * showing something else). Each update starts from the latest selection written, not from the last render:
 * react-router's functional setSearchParams receives the rendered params, so two quick updates (End on the date strip,
 * then Enter on a district) would otherwise let the second undo the first. A rejected value stays in the link, verbatim,
 * until that value itself is changed, as a valid but absent one does: an unrelated click never erases what the link
 * asked for, or the page's notice about it. An update replaces the history entry, except one with `push` (going down a
 * level), so Back goes up a level and never steps through weeks or districts.
 */
export type SelectionUpdate = (change: Partial<LocalSelection>, options?: { push?: boolean }) => void

export function useLocalSelection(): [LocalSelection, SelectionUpdate, RejectedSelection] {
  const [params, setParams] = useSearchParams()
  const selection = useMemo(() => parseLocalSelection(params), [params])
  const rejected = useMemo(() => rejectedParams(params), [params])
  const latest = useRef(selection)
  const latestRejected = useRef(rejected)
  useLayoutEffect(() => {
    latest.current = selection
    latestRejected.current = rejected
  }, [selection, rejected])
  const update = useCallback<SelectionUpdate>(
    (change, options) => {
      const next = { ...latest.current, ...change }
      const kept = { ...latestRejected.current }
      for (const name of REJECTABLE) if (name in change) kept[name] = null
      latest.current = next
      latestRejected.current = kept
      setParams(toLocalParams(next, kept), { replace: !options?.push })
    },
    [setParams],
  )
  return [selection, update, rejected]
}
