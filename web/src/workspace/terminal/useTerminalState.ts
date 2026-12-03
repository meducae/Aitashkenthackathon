/**
 * `useTerminalState()` returns `[state, update]`: the terminal state of the current URL and an updater that writes a
 * patch. Selections add a history entry; scrubbing the replay frame replaces it (or pass `{ history }`); a patch that
 * changes nothing does neither. Each update
 * starts from the latest state written, so two quick updates never undo each other. A changed selection resets the
 * view's paging (`offset`, `page`); other page-local keys stay.
 *
 * Legacy keys in the URL are read as their terminal keys at once and rewritten (replacing the entry) after the first
 * render. Mount the hook only in a view that reads its fields from it: the shell and its toolbar use useTerminalHref,
 * which reads legacy keys too but never rewrites a URL a view that has not moved yet still reads.
 */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import { useSearchParams } from 'react-router'
import {
  applyPatch,
  isScrub,
  sameState,
  migrateLegacyParams,
  parseTerminalState,
  terminalHref,
  writeTerminalState,
  type TerminalPatch,
  type TerminalState,
} from './state'

export interface UpdateOptions {
  history?: 'push' | 'replace'
}

/** The terminal state of a URL, legacy keys read as their terminal keys. */
export function readTerminalState(params: URLSearchParams): TerminalState {
  return parseTerminalState(migrateLegacyParams(params) ?? params)
}

export type TerminalUpdate = (patch: TerminalPatch, options?: UpdateOptions) => void

export function useTerminalState(): [TerminalState, TerminalUpdate] {
  const [params, setParams] = useSearchParams()
  const state = useMemo(() => readTerminalState(params), [params])
  const latest = useRef({ state, params })
  useLayoutEffect(() => {
    latest.current = { state, params }
  }, [state, params])

  useEffect(() => {
    const migrated = migrateLegacyParams(params)
    if (migrated) setParams(migrated, { replace: true })
  }, [params, setParams])

  const update = useCallback<TerminalUpdate>(
    (patch, options) => {
      const { state: current, params: currentParams } = latest.current
      const next = applyPatch(current, patch)
      // Nothing changed: no history entry, paging kept.
      if (sameState(current, next)) return
      const out = writeTerminalState(next, migrateLegacyParams(currentParams) ?? currentParams)
      if (!isScrub(patch)) {
        out.delete('offset')
        out.delete('page')
      }
      latest.current = { state: next, params: out }
      setParams(out, { replace: (options?.history ?? (isScrub(patch) ? 'replace' : 'push')) === 'replace' })
    },
    [setParams],
  )
  return [state, update]
}

/** Builds links to other views that carry the current terminal state: `href('/grafik', { chart: 'area' })`. */
export function useTerminalHref(): (path: string, patch?: TerminalPatch) => string {
  const [params] = useSearchParams()
  const state = useMemo(() => readTerminalState(params), [params])
  return useCallback((path: string, patch?: TerminalPatch) => terminalHref(path, state, patch), [state])
}
