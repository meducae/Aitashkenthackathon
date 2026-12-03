/**
 * The terminal's panel sizes and folds, kept per browser (not in the URL: they are the analyst's desk, not the
 * analysis). Every value is clamped on read, so a stored value from another screen or an older build cannot break the
 * layout; storage that throws (private mode, quota) leaves the defaults for the session. A fold the analyst never chose
 * is stored as null, so a default that depends on the screen (the inspector folded under 1440 px) is never saved.
 * Writes happen after the change settles (a drag writes once, not on every pointer move).
 */
import { useCallback, useEffect, useRef, useState } from 'react'

export const TERMINAL_LAYOUT_KEY = 'xray.terminal.layout'

export type FoldablePanel = 'watch' | 'dock' | 'inspector'

export interface TerminalLayoutPrefs {
  watch: number
  inspector: number
  dock: number
  /** null: not chosen; the screen decides. */
  folded: Record<FoldablePanel, boolean | null>
}

export const LIMITS = {
  watch: { min: 240, max: 480, initial: 304 },
  inspector: { min: 280, max: 520, initial: 320 },
  dock: { min: 120, max: 560, initial: 240 },
} as const

export type SizedPanel = keyof typeof LIMITS

/** The share of the terminal a side panel or the dock may take, so the canvas stays dominant on any screen. */
export const SHARE = { watch: 0.26, inspector: 0.28, dock: 0.5 } as const

export const DEFAULT_PREFS: TerminalLayoutPrefs = {
  watch: LIMITS.watch.initial,
  inspector: LIMITS.inspector.initial,
  dock: LIMITS.dock.initial,
  folded: { watch: null, dock: null, inspector: null },
}

export function clampSize(panel: SizedPanel, value: number): number {
  const { min, max } = LIMITS[panel]
  return Math.round(Math.min(max, Math.max(min, value)))
}

/** The largest size a panel may take in a terminal of `extent` px (its width, or its height for the dock). */
export function maxSize(panel: SizedPanel, extent: number): number {
  const { min, max } = LIMITS[panel]
  if (!(extent > 0)) return max
  return Math.max(min, Math.min(max, Math.floor(extent * SHARE[panel])))
}

function read(): TerminalLayoutPrefs {
  try {
    const raw = localStorage.getItem(TERMINAL_LAYOUT_KEY)
    if (!raw) return DEFAULT_PREFS
    const v = JSON.parse(raw) as Partial<TerminalLayoutPrefs>
    const size = (p: SizedPanel) => (typeof v[p] === 'number' && Number.isFinite(v[p]) ? clampSize(p, v[p]) : DEFAULT_PREFS[p])
    const fold = (p: FoldablePanel) => (typeof v.folded?.[p] === 'boolean' ? v.folded[p] : null)
    return {
      watch: size('watch'),
      inspector: size('inspector'),
      dock: size('dock'),
      folded: { watch: fold('watch'), dock: fold('dock'), inspector: fold('inspector') },
    }
  } catch {
    return DEFAULT_PREFS
  }
}

const WRITE_DELAY_MS = 250

export function useTerminalLayoutPrefs(): [TerminalLayoutPrefs, (change: (prev: TerminalLayoutPrefs) => TerminalLayoutPrefs) => void] {
  const [prefs, setPrefs] = useState(read)
  const initial = useRef(prefs)
  useEffect(() => {
    if (prefs === initial.current) return
    const timer = setTimeout(() => {
      try {
        localStorage.setItem(TERMINAL_LAYOUT_KEY, JSON.stringify(prefs))
      } catch {
        // Kept for this session only.
      }
    }, WRITE_DELAY_MS)
    return () => clearTimeout(timer)
  }, [prefs])
  const update = useCallback((change: (prev: TerminalLayoutPrefs) => TerminalLayoutPrefs) => setPrefs(change), [])
  return [prefs, update]
}
