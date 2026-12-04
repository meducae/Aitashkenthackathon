/**
 * The floating sidebar's width and fold (directive 15 §7.2), kept per browser and clamped to the viewport. The width
 * stays while the sidebar is folded, so unfolding restores it. The old fold key (railPrefs) is read once as the fold
 * when no preference exists yet, and kept in step for the sign-in exit that reads it.
 */
import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { RAIL_COLLAPSED_KEY } from './railPrefs'

export const SIDEBAR_KEY = 'xray.workspace.sidebar.v1'
/** Expanded widths in px: the Uzbek labels need about 220; wider than 320 takes the workspace's room. */
export const SIDEBAR_WIDTH = { min: 220, max: 320, default: 240 } as const
/** The sidebar never takes more than this share of the viewport. */
const VIEWPORT_SHARE = 0.25

export interface SidebarPrefs {
  width: number
  collapsed: boolean
}

export function clampWidth(width: number, viewport: number): number {
  const ceiling = Math.max(SIDEBAR_WIDTH.min, Math.min(SIDEBAR_WIDTH.max, Math.floor(viewport * VIEWPORT_SHARE)))
  const wanted = Number.isFinite(width) ? width : SIDEBAR_WIDTH.default
  return Math.round(Math.min(ceiling, Math.max(SIDEBAR_WIDTH.min, wanted)))
}

function readPrefs(viewport: number): SidebarPrefs {
  let stored: Partial<SidebarPrefs> | null = null
  let legacyFold = false
  try {
    const raw = localStorage.getItem(SIDEBAR_KEY)
    stored = raw ? (JSON.parse(raw) as Partial<SidebarPrefs>) : null
    legacyFold = localStorage.getItem(RAIL_COLLAPSED_KEY) === '1'
  } catch {
    // storage unavailable or a damaged value: the defaults
  }
  const width = typeof stored?.width === 'number' ? stored.width : SIDEBAR_WIDTH.default
  const collapsed = typeof stored?.collapsed === 'boolean' ? stored.collapsed : legacyFold
  return { width: clampWidth(width, viewport), collapsed }
}

function writePrefs(prefs: SidebarPrefs) {
  try {
    localStorage.setItem(SIDEBAR_KEY, JSON.stringify(prefs))
    localStorage.setItem(RAIL_COLLAPSED_KEY, prefs.collapsed ? '1' : '0')
  } catch {
    // Storage unavailable: the choice holds until the page is closed.
  }
}

/** The sidebar's preference and its updater; the stored width is clamped again when the viewport changes. */
export function useSidebarPrefs(): [SidebarPrefs, (change: Partial<SidebarPrefs>) => void] {
  const [prefs, setPrefs] = useState(() => readPrefs(window.innerWidth))
  useEffect(() => {
    const onResize = () =>
      setPrefs((p) => {
        const width = clampWidth(p.width, window.innerWidth)
        if (width === p.width) return p
        const next = { ...p, width }
        writePrefs(next)
        return next
      })
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])
  const update = useCallback((change: Partial<SidebarPrefs>) => {
    setPrefs((p) => {
      const next = { ...p, ...change, width: clampWidth(change.width ?? p.width, window.innerWidth) }
      writePrefs(next)
      return next
    })
  }, [])
  return [prefs, update]
}

export const NAV_GROUPS_KEY = 'xray.workspace.navGroups.v1'

function readFoldedGroups(): Set<string> {
  try {
    const raw = localStorage.getItem(NAV_GROUPS_KEY)
    const parsed: unknown = raw ? JSON.parse(raw) : []
    return new Set(Array.isArray(parsed) ? parsed.filter((g): g is string => typeof g === 'string') : [])
  } catch {
    return new Set()
  }
}

/**
 * The sidebar groups the user folded (F2e), kept per browser; every group starts open. On each navigation the group
 * holding the current page opens, so the current destination is never hidden behind a folded name.
 */
export function useFoldedGroups(pathname: string, currentGroup: string | null): [ReadonlySet<string>, (group: string) => void] {
  const [folded, setFolded] = useState(readFoldedGroups)
  // React's pattern for reacting to a changed value during render: no frame shows the current group folded.
  const [seenPath, setSeenPath] = useState<string | null>(null)
  let shown: ReadonlySet<string> = folded
  if (pathname !== seenPath) {
    setSeenPath(pathname)
    if (currentGroup && folded.has(currentGroup)) {
      const next = new Set(folded)
      next.delete(currentGroup)
      setFolded(next)
      shown = next
    }
  }
  useEffect(() => {
    try {
      localStorage.setItem(NAV_GROUPS_KEY, JSON.stringify([...folded]))
    } catch {
      // Storage unavailable: the groups stay as chosen until the page is closed.
    }
  }, [folded])
  const toggle = useCallback((group: string) => {
    setFolded((current) => {
      const next = new Set(current)
      if (next.has(group)) next.delete(group)
      else next.add(group)
      return next
    })
  }, [])
  return [shown, toggle]
}

/** Whether a media query matches now; false without matchMedia (tests, old browsers). */
export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const media = typeof window.matchMedia === 'function' ? window.matchMedia(query) : null
      media?.addEventListener('change', onChange)
      return () => media?.removeEventListener('change', onChange)
    },
    () => (typeof window.matchMedia === 'function' ? window.matchMedia(query).matches : false),
    () => false,
  )
}
