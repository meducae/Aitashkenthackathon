/**
 * A tab opened before a deploy still runs the old build. When it later loads a page whose chunk the deploy replaced,
 * Vite raises `vite:preloadError` («Unable to preload CSS for /assets/…»). The page then reloads once to fetch the new
 * build. A session-storage stamp stops a loop: within a minute of that reload the error is left to the page's error
 * view (RouteError), and without storage there is no reload at all.
 */
export const PRELOAD_RELOAD_KEY = 'xray.preload-reload'
const LOOP_WINDOW_MS = 60_000

interface ReloadTarget {
  addEventListener: Window['addEventListener']
  removeEventListener: Window['removeEventListener']
  sessionStorage: Storage
  location: { reload(): void }
}

export function installPreloadRecovery(target: ReloadTarget = window): () => void {
  const onPreloadError = (event: Event) => {
    const now = Date.now()
    try {
      const last = Number(target.sessionStorage.getItem(PRELOAD_RELOAD_KEY)) || 0
      if (now - last < LOOP_WINDOW_MS) return
      target.sessionStorage.setItem(PRELOAD_RELOAD_KEY, String(now))
    } catch {
      return
    }
    event.preventDefault()
    target.location.reload()
  }
  target.addEventListener('vite:preloadError', onPreloadError)
  return () => target.removeEventListener('vite:preloadError', onPreloadError)
}
