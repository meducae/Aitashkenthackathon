/**
 * Hover shared between synchronised views (a date under the crosshair, a region under the pointer). It lives in memory
 * only, never in the URL or history, and is cleared when the pointer leaves.
 */
import { useSyncExternalStore } from 'react'

export interface TerminalHover {
  /** ISO date under a chart's crosshair. */
  date?: string
  region?: string
  district?: string
  product_key?: string
  entity?: string
}

let current: TerminalHover | null = null
const listeners = new Set<() => void>()

export function setTerminalHover(next: TerminalHover | null): void {
  if (next === current) return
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
