/**
 * The one selection of the district workspace: product key, observed period and district (by SOATO code).
 * It lives in the URL, so the map, the date strip, the table, the chart and the evidence sheet all read the same value
 * and a copied link reopens the same observation. Exported for other screens that open a district observation.
 */
import { useCallback, useLayoutEffect, useMemo, useRef } from 'react'
import { useSearchParams } from 'react-router'

export interface LocalSelection {
  productKey: string | null
  /** ISO date of an observed period start; null = the latest observed period. */
  period: string | null
  /** SOATO code of the selected district; null = none selected. */
  soato: string | null
  /** The workspace's synthetic evaluation mode (?eval=1): its label stays on this screen too. */
  synthetic: boolean
}

export const SELECTION_PARAMS = {
  productKey: 'mahsulot',
  period: 'davr',
  soato: 'tuman',
  synthetic: 'eval',
} as const

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const SOATO = /^\d{4,10}$/
const KEY = /^[\w.:~-]{1,120}$/

function valid(value: string | null, pattern: RegExp): string | null {
  return value && pattern.test(value) ? value : null
}

export function parseLocalSelection(params: URLSearchParams): LocalSelection {
  return {
    productKey: valid(params.get(SELECTION_PARAMS.productKey), KEY),
    period: valid(params.get(SELECTION_PARAMS.period), ISO_DATE),
    soato: valid(params.get(SELECTION_PARAMS.soato), SOATO),
    synthetic: params.get(SELECTION_PARAMS.synthetic) === '1',
  }
}

export function toLocalParams(selection: LocalSelection): URLSearchParams {
  const out = new URLSearchParams()
  if (selection.productKey) out.set(SELECTION_PARAMS.productKey, selection.productKey)
  if (selection.period) out.set(SELECTION_PARAMS.period, selection.period)
  if (selection.soato) out.set(SELECTION_PARAMS.soato, selection.soato)
  if (selection.synthetic) out.set(SELECTION_PARAMS.synthetic, '1')
  return out
}

/** Link to a district observation (for other screens). */
export function localHref(selection: Partial<LocalSelection>): string {
  const qs = toLocalParams({ productKey: null, period: null, soato: null, synthetic: false, ...selection }).toString()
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
 * The selection and its updater. Each update starts from the latest selection written, not from the last render:
 * react-router's functional setSearchParams receives the rendered params, so two quick updates (End on the date strip,
 * then Enter on a district) would otherwise let the second undo the first.
 */
export function useLocalSelection(): [LocalSelection, (change: Partial<LocalSelection>) => void] {
  const [params, setParams] = useSearchParams()
  const selection = useMemo(() => parseLocalSelection(params), [params])
  const latest = useRef(selection)
  useLayoutEffect(() => {
    latest.current = selection
  }, [selection])
  const update = useCallback(
    (change: Partial<LocalSelection>) => {
      const next = { ...latest.current, ...change }
      latest.current = next
      setParams(toLocalParams(next), { replace: true })
    },
    [setParams],
  )
  return [selection, update]
}
