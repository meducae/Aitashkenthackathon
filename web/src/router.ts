import { useSyncExternalStore } from 'react'

// Minimal history router: two routes do not justify a routing dependency.
const listeners = new Set<() => void>()

function subscribe(listener: () => void) {
  listeners.add(listener)
  window.addEventListener('popstate', listener)
  return () => {
    listeners.delete(listener)
    window.removeEventListener('popstate', listener)
  }
}

export function usePathname() {
  return useSyncExternalStore(
    subscribe,
    () => window.location.pathname,
    () => '/',
  )
}

export function navigate(to: string) {
  const url = new URL(to, window.location.href)
  const samePath = url.pathname === window.location.pathname
  if (url.href !== window.location.href) window.history.pushState(null, '', url)
  listeners.forEach((l) => l())
  if (url.hash) {
    // Wait for the target route to render before scrolling to its anchor.
    requestAnimationFrame(() => document.getElementById(url.hash.slice(1))?.scrollIntoView({ behavior: 'smooth' }))
  } else if (!samePath) {
    window.scrollTo(0, 0)
  }
}
