// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { PRELOAD_RELOAD_KEY, installPreloadRecovery } from './preloadRecovery'

function fakeWindow(storage: Storage = window.sessionStorage) {
  const events = new EventTarget()
  return {
    addEventListener: events.addEventListener.bind(events) as Window['addEventListener'],
    removeEventListener: events.removeEventListener.bind(events) as Window['removeEventListener'],
    sessionStorage: storage,
    location: { reload: vi.fn() },
    fire() {
      const event = new Event('vite:preloadError', { cancelable: true })
      events.dispatchEvent(event)
      return event
    },
  }
}

describe('installPreloadRecovery', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-04T06:00:00Z'))
  })
  afterEach(() => vi.useRealTimers())

  it('reloads once when a chunk of the previous build is gone, and swallows the error', () => {
    const win = fakeWindow()
    installPreloadRecovery(win)
    const event = win.fire()
    expect(win.location.reload).toHaveBeenCalledTimes(1)
    expect(event.defaultPrevented).toBe(true)
    expect(window.sessionStorage.getItem(PRELOAD_RELOAD_KEY)).toBe(String(Date.now()))
  })

  it('never loops: right after its reload the error is left to the page', () => {
    const win = fakeWindow()
    installPreloadRecovery(win)
    win.fire()
    vi.advanceTimersByTime(5_000)
    const again = win.fire()
    expect(win.location.reload).toHaveBeenCalledTimes(1)
    expect(again.defaultPrevented).toBe(false)
    // A later deploy, minutes on, may reload once more.
    vi.advanceTimersByTime(60_000)
    win.fire()
    expect(win.location.reload).toHaveBeenCalledTimes(2)
  })

  it('does not reload without session storage, since nothing could stop a loop', () => {
    const broken = {
      getItem: () => {
        throw new Error('denied')
      },
    } as unknown as Storage
    const win = fakeWindow(broken)
    installPreloadRecovery(win)
    expect(win.fire().defaultPrevented).toBe(false)
    expect(win.location.reload).not.toHaveBeenCalled()
  })

  it('stops listening when uninstalled', () => {
    const win = fakeWindow()
    installPreloadRecovery(win)()
    win.fire()
    expect(win.location.reload).not.toHaveBeenCalled()
  })
})
