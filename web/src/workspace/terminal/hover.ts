/**
 * Hover shared between synchronised views (a date under the crosshair, a region under the pointer). It lives in memory
 * only, never in the URL or history, and is cleared when the pointer leaves.
 */
import { useSyncExternalStore } from 'react'

export interface TerminalHover {
  /** Which view set it (a chart does not follow its own hover). */
  source?: string
  /** ISO date under a chart's crosshair. */
  date?: string
  region?: string
  district?: string
  product_key?: string
  entity?: string
}

let current: TerminalHover | null = null
const listeners = new Set<() => void>()

function same(a: TerminalHover | null, b: TerminalHover | null): boolean {
  if (a === b) return true
  if (!a || !b) return false
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]) as Set<keyof TerminalHover>
  return [...keys].every((k) => a[k] === b[k])
}

/** Sets the shared hover; an equal value (a new object on every pointer move) notifies nobody. */
export function setTerminalHover(next: TerminalHover | null): void {
  if (same(next, current)) return
  current = next
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

const read = () => current

export function useTerminalHover(): TerminalHover | null {
  return useSyncExternalStore(subscribe, read, read)
}
