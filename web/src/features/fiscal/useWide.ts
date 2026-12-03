/** Whether the receipt inspector fits beside the ledger (64rem and wider); below that it opens as a drawer. */
import { useSyncExternalStore } from 'react'

const QUERY = '(min-width: 64rem)'

function media(): MediaQueryList | null {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function' ? window.matchMedia(QUERY) : null
}

function subscribe(notify: () => void): () => void {
  const list = media()
  list?.addEventListener?.('change', notify)
  return () => list?.removeEventListener?.('change', notify)
}

export function useWide(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => media()?.matches ?? true,
    () => true,
  )
}
