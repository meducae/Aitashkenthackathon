/**
 * The terminal's panel sizes and folds, kept per browser (not in the URL: they are the analyst's desk, not the
 * analysis). Every value is clamped on read, so a stored value from a wider screen or an older build cannot break the
 * layout; storage that throws (private mode, quota) leaves the defaults for the session.
 */
import { useCallback, useState } from 'react'

export const TERMINAL_LAYOUT_KEY = 'xray.terminal.layout'

export type FoldablePanel = 'watch' | 'dock' | 'inspector'

export interface TerminalLayoutPrefs {
  watch: number
  inspector: number
  dock: number
  folded: Record<FoldablePanel, boolean>
}

export const LIMITS = {
  watch: { min: 240, max: 480, initial: 304 },
  inspector: { min: 280, max: 520, initial: 320 },
  dock: { min: 120, max: 560, initial: 240 },
} as const

export type SizedPanel = keyof typeof LIMITS

export const DEFAULT_PREFS: TerminalLayoutPrefs = {
  watch: LIMITS.watch.initial,
  inspector: LIMITS.inspector.initial,
  dock: LIMITS.dock.initial,
  folded: { watch: false, dock: false, inspector: false },
}

export function clampSize(panel: SizedPanel, value: number): number {
  const { min, max } = LIMITS[panel]
  return Math.round(Math.min(max, Math.max(min, value)))
}

/** Under 1440 px the canvas needs the room: the inspector starts folded until the analyst opens it. */
function initialPrefs(): TerminalLayoutPrefs {
  const narrow = typeof window !== 'undefined' && window.innerWidth < 1440
  return narrow ? { ...DEFAULT_PREFS, folded: { ...DEFAULT_PREFS.folded, inspector: true } } : DEFAULT_PREFS
}

function read(): TerminalLayoutPrefs {
  try {
    const raw = localStorage.getItem(TERMINAL_LAYOUT_KEY)
    if (!raw) return initialPrefs()
    const v = JSON.parse(raw) as Partial<TerminalLayoutPrefs>
    const size = (p: SizedPanel) => (typeof v[p] === 'number' && Number.isFinite(v[p]) ? clampSize(p, v[p]) : DEFAULT_PREFS[p])
    const fold = (p: FoldablePanel) => v.folded?.[p] === true
    return {
      watch: size('watch'),
      inspector: size('inspector'),
      dock: size('dock'),
      folded: { watch: fold('watch'), dock: fold('dock'), inspector: fold('inspector') },
    }
  } catch {
    return initialPrefs()
  }
}

export function useTerminalLayoutPrefs(): [TerminalLayoutPrefs, (change: (prev: TerminalLayoutPrefs) => TerminalLayoutPrefs) => void] {
  const [prefs, setPrefs] = useState(read)
  const update = useCallback((change: (prev: TerminalLayoutPrefs) => TerminalLayoutPrefs) => {
    setPrefs((prev) => {
      const next = change(prev)
      try {
        localStorage.setItem(TERMINAL_LAYOUT_KEY, JSON.stringify(next))
      } catch {
        // Kept for this session only.
      }
      return next
    })
  }, [])
  return [prefs, update]
}
