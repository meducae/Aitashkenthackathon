// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { StrictMode, useState } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { IntroEngine } from '../engine/IntroEngine'

/**
 * Lifecycle tests with the WebGL engine replaced by a fake: the decision logic, skip handling,
 * fallbacks, StrictMode and cleanup run for real.
 */
interface FakeOpts {
  onComplete?: () => void
  onFailure?: () => void
}

const engines: (IntroEngine & { opts: FakeOpts; disposed: boolean })[] = []
let behaviour: 'ok' | 'reject' | 'hang' = 'ok'

vi.mock('../engine/IntroEngine', () => ({
  createIntroEngine: (opts: FakeOpts) => {
    if (behaviour === 'reject') return Promise.reject(new Error('texture failed'))
    if (behaviour === 'hang') return new Promise(() => {})
    let time = 0
    const e = {
      opts,
      disposed: false,
      play: vi.fn(() => {
        e.playing = true
      }),
      pause: vi.fn(),
      seek: vi.fn((t: number) => {
        time = t
      }),
      finish: vi.fn(() => {
        time = 4.4
        e.playing = false
      }),
      get time() {
        return time
      },
      playing: false,
      stats: () => ({ frames: 0, meanFrameMs: 0, p95FrameMs: 0, pixelRatio: 1, downgraded: false }),
      captureStill: () => '',
      dispose: vi.fn(() => {
        e.disposed = true
      }),
    }
    engines.push(e as never)
    return Promise.resolve(e)
  },
}))

function stubWebGL(available: boolean) {
  const gl = { getExtension: () => ({ loseContext: () => {} }) }
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(((type: string) =>
    available && type === 'webgl2' ? gl : null) as never)
}

/** A page hosting the intro as the app's intro page does: the stage's host, the emblem's slot and the page heading. */
async function loadHost() {
  vi.resetModules() // fresh in-memory "consumed" flag and WebGL detection cache
  const { IntroExperience } = await import('../IntroExperience')
  return function Host() {
    const [host, setHost] = useState<HTMLElement | null>(null)
    const [slot, setSlot] = useState<HTMLElement | null>(null)
    return (
      <main ref={setHost}>
        <h1 tabIndex={-1}>Narxlar skriningi</h1>
        <div ref={setSlot} className="hero__slot" />
        <IntroExperience host={host} slot={slot} />
        <a href="https://commons.wikimedia.org/wiki/File:Emblem_of_Uzbekistan.svg">Manba</a>
      </main>
    )
  }
}

async function mountHome({ strict = false } = {}) {
  const Host = await loadHost()
  const ui = strict ? (
    <StrictMode>
      <Host />
    </StrictMode>
  ) : (
    <Host />
  )
  return render(ui)
}

const live = () => engines.filter((e) => !e.disposed)
const html = () => document.documentElement

beforeEach(() => {
  engines.length = 0
  behaviour = 'ok'
  sessionStorage.clear()
  localStorage.clear()
  window.history.replaceState(null, '', '/')
  window.scrollTo = vi.fn() as never
  window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })) as never
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('IntroExperience', () => {
  it('plays on load and hands the page back when complete, remembering nothing', async () => {
    stubWebGL(true)
    await mountHome()
    expect(html().dataset.intro).toBe('loading')
    expect(html().classList.contains('intro-lock')).toBe(true)
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    const [e] = engines
    expect(e.play).toHaveBeenCalledWith(0)
    // Decision 55: nothing is stored, so the next load plays again.
    expect([sessionStorage.length, localStorage.length]).toEqual([0, 0])

    act(() => e.opts.onComplete?.())
    expect(html().dataset.intro).toBeUndefined()
    expect(html().classList.contains('intro-lock')).toBe(false)
    expect(screen.queryByRole('button', { name: /O‘tkazib yuborish/ })).toBeNull()
  })

  it('skips with the button, Escape or a wheel gesture', async () => {
    stubWebGL(true)
    for (const action of ['button', 'escape', 'wheel'] as const) {
      sessionStorage.clear()
      localStorage.clear()
      engines.length = 0
      const { unmount } = await mountHome()
      await waitFor(() => expect(html().dataset.intro).toBe('playing'))
      if (action === 'button') fireEvent.click(screen.getByRole('button', { name: /O‘tkazib yuborish/ }))
      if (action === 'escape') fireEvent.keyDown(window, { key: 'Escape' })
      if (action === 'wheel') {
        const real = performance.now()
        vi.spyOn(performance, 'now').mockReturnValue(real + 1000) // past the inertia grace period
        fireEvent.wheel(window)
        vi.mocked(performance.now).mockRestore()
      }
      expect(html().dataset.intro, action).toBeUndefined()
      expect(engines[0].finish, action).toHaveBeenCalled()
      unmount()
    }
  })

  it('offers skip as an icon-only button named for screen readers, without visible text (decision 49)', async () => {
    stubWebGL(true)
    await mountHome()
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    const button = screen.getByRole('button', { name: 'O‘tkazib yuborish' })
    expect(button.textContent).toBe('')
    expect(button.querySelector('svg[aria-hidden="true"]')).not.toBeNull()
    expect(button.getAttribute('title')).toBe('O‘tkazib yuborish (Esc)')
  })

  it('plays again for a returning visitor: what an older build stored counts for nothing', async () => {
    stubWebGL(true)
    sessionStorage.setItem('intro:v1:played', '1')
    localStorage.setItem('intro:v1:last-played', String(Date.now()))
    await mountHome()
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    expect(engines[0].play).toHaveBeenCalledWith(0)
  })

  it('renders the final frame without animation under reduced motion', async () => {
    stubWebGL(true)
    vi.spyOn(window, 'matchMedia').mockImplementation(
      (query: string) =>
        ({ matches: query.includes('prefers-reduced-motion'), media: query, addEventListener() {}, removeEventListener() {} }) as never,
    )
    await mountHome()
    expect(html().dataset.intro).toBeUndefined()
    expect(screen.queryByRole('button', { name: /O‘tkazib yuborish/ })).toBeNull()
    await waitFor(() => expect(engines[0]?.finish).toHaveBeenCalled())
    expect(engines[0].play).not.toHaveBeenCalled()
  })

  it('uses the still image and never loads the engine without WebGL2', async () => {
    stubWebGL(false)
    const { container } = await mountHome()
    expect(html().dataset.intro).toBeUndefined()
    expect(container.querySelector('.hero__slot img.hero__still')).not.toBeNull()
    await act(async () => {})
    expect(engines).toHaveLength(0)
  })

  it('falls back to the still image when the engine fails to load', async () => {
    stubWebGL(true)
    behaviour = 'reject'
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    const { container } = await mountHome()
    await waitFor(() => expect(container.querySelector('img.hero__still')).not.toBeNull())
    expect(html().dataset.intro).toBeUndefined()
    expect(html().classList.contains('intro-lock')).toBe(false)
  })

  it('never blocks the page for longer than the load budget', async () => {
    stubWebGL(true)
    behaviour = 'hang'
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await mountHome()
    expect(html().dataset.intro).toBe('loading')
    await act(async () => {
      vi.advanceTimersByTime(3300)
    })
    expect(html().dataset.intro).toBeUndefined()
  })

  it('keeps exactly one engine alive under StrictMode and disposes it on unmount', async () => {
    stubWebGL(true)
    const { unmount } = await mountHome({ strict: true })
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    expect(live()).toHaveLength(1)
    unmount()
    expect(live()).toHaveLength(0)
    expect(html().dataset.intro).toBeUndefined()
    expect(html().classList.contains('intro-lock')).toBe(false)
  })

  it('plays again when the page mounts again in the same page lifetime (navigation back to it)', async () => {
    stubWebGL(true)
    const Host = await loadHost()
    const first = render(<Host />)
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    first.unmount()
    render(<Host />)
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    expect(engines).toHaveLength(2)
    expect(engines[1].play).toHaveBeenCalledWith(0)
    expect(screen.getByRole('button', { name: /O‘tkazib yuborish/ })).toBeTruthy()
  })
})

describe('IntroExperience scroll intent', () => {
  it('ignores wheel events in the first moments (trackpad inertia from the previous page)', async () => {
    stubWebGL(true)
    await mountHome()
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    fireEvent.wheel(window)
    expect(html().dataset.intro).toBe('playing')
  })
})

describe('IntroExperience keyboard', () => {
  it('moves focus to the hero heading when Esc is pressed on the skip button', async () => {
    stubWebGL(true)
    await mountHome()
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    const button = screen.getByRole('button', { name: /O‘tkazib yuborish/ })
    button.focus()
    fireEvent.keyDown(button, { key: 'Escape' })
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1 }))
  })

  it('moves focus to the hero heading when the skip button is used', async () => {
    stubWebGL(true)
    await mountHome()
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    const button = screen.getByRole('button', { name: /O‘tkazib yuborish/ })
    button.focus()
    fireEvent.click(button)
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1 }))
    expect(html().dataset.intro).toBeUndefined()
  })
})

describe('IntroExperience focus handling', () => {
  it('ignores focus events that are not on a page element, but skips when keyboard focus enters the page', async () => {
    stubWebGL(true)
    await mountHome()
    await waitFor(() => expect(html().dataset.intro).toBe('playing'))
    document.dispatchEvent(new FocusEvent('focusin'))
    document.body.dispatchEvent(new FocusEvent('focusin', { bubbles: true }))
    screen.getByRole('button', { name: /O‘tkazib yuborish/ }).focus()
    expect(html().dataset.intro).toBe('playing')
    act(() => screen.getAllByRole('link')[0].focus())
    expect(html().dataset.intro).toBeUndefined()
  })
})
