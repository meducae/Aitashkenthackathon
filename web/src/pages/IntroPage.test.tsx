// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useLayoutEffect } from 'react'
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { FROM_INTRO } from '../app/introHandover'
import { footer, PRODUCT_NAME } from '../content'
import type { IntroDecision } from '../intro/introPolicy'
import { homeFor } from '../workspace/nav'
import { DURATION } from '../intro/timeline'
import { IntroPage, LEAVE_FALLBACK_MS, SIGN_IN_PATH } from './IntroPage'

// The intro is replaced by a probe that behaves like IntroExperience towards the page: it marks <html data-intro>
// ('playing', or 'loading' while the engine loads; nothing in static mode), and `finish` removes the mark as the end, a
// skip or a give-up does.
const probe = vi.hoisted(() => ({ mounted: 0, props: null as { host: HTMLElement | null; slot: HTMLElement | null } | null, mark: 'playing' as string | null }))
vi.mock('../intro/IntroExperience', () => ({
  IntroExperience: (props: { host: HTMLElement | null; slot: HTMLElement | null }) => {
    probe.props = props
    useLayoutEffect(() => {
      probe.mounted += 1
      if (probe.mark) document.documentElement.dataset.intro = probe.mark
      return () => {
        probe.mounted -= 1
        delete document.documentElement.dataset.intro
      }
    }, [])
    return <div className="intro-stage" data-testid="intro" />
  },
}))
// MutationObserver callbacks run as microtasks: the async act lets the page see the end.
const finish = () =>
  act(async () => {
    delete document.documentElement.dataset.intro
  })
/** The sequence runs its full length (the page's clock moves past DURATION), then ends. */
const endNaturally = async () => {
  const start = performance.now()
  vi.spyOn(performance, 'now').mockReturnValue(start + DURATION * 1000)
  await finish()
}
/** The visitor skips (Esc), and the intro ends at once, as IntroExperience does. */
const skip = async () => {
  fireEvent.keyDown(window, { key: 'Escape' })
  await finish()
}

const policy = vi.hoisted(() => ({ decision: { mode: 'full', reason: 'every-load', webgl: true } as IntroDecision }))
vi.mock('../intro/introPolicy', () => ({ readIntroEnvironment: () => ({}), decideIntro: () => policy.decision }))

const PERMISSIONS = new Set(['market.read', 'signals.read', 'cases.read'])
const auth = vi.hoisted(() => ({ state: { user: null as object | null, loading: false } }))
vi.mock('../app/auth', () => ({
  useAuth: () => ({ ...auth.state, can: (p: string) => PERMISSIONS.has(p), signIn: vi.fn(), signOut: vi.fn() }),
}))
const HOME = homeFor((p) => PERMISSIONS.has(p))

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>
}

function open() {
  const router = createMemoryRouter(
    [
      { path: '/', element: <IntroPage /> },
      { path: '*', element: <Where /> },
    ],
    { initialEntries: ['/'] },
  )
  render(<RouterProvider router={router} />)
  return router
}
const at = (router: ReturnType<typeof open>) => router.state.location.pathname

beforeEach(() => {
  policy.decision = { mode: 'full', reason: 'every-load', webgl: true }
  auth.state = { user: null, loading: false }
  probe.mark = 'playing'
  probe.props = null
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.restoreAllMocks()
  delete document.documentElement.dataset.intro
  delete document.documentElement.dataset.reducedMotion
})

describe('IntroPage', () => {
  it('plays the intro in its own host with a slot, the product name as the heading and the disclaimer', () => {
    const router = open()
    expect(screen.getByTestId('intro')).toBeTruthy()
    expect(at(router)).toBe('/')
    const main = screen.getByRole('main')
    expect(probe.props?.host).toBe(main)
    expect(probe.props?.slot).toBe(screen.getByTestId('intro-slot'))
    expect(screen.getByRole('heading', { level: 1, name: PRODUCT_NAME })).toBeTruthy()
    expect(main.textContent).toContain(footer.disclaimer)
    expect(main.textContent).toContain(footer.emblemCredit)
    expect(screen.getByRole('link', { name: 'Manba' }).getAttribute('rel')).toBe('noreferrer')
    // The disclaimer follows the intro's nav reveal, so it never crosses the HUD while the sequence runs.
    const note = screen.getByText(footer.disclaimer, { exact: false }).closest('p')!
    expect(note.classList.contains('reveal-item')).toBe(true)
    expect(note.style.getPropertyValue('--r')).toBe('var(--reveal-nav, 1)')
    expect(main.hasAttribute('data-leaving')).toBe(false)
  })

  it('when the sequence has run its length and ends, fades out and then goes to the sign-in page', async () => {
    const router = open()
    await endNaturally()
    const main = screen.getByRole('main')
    expect(main.hasAttribute('data-leaving')).toBe(true)
    expect(at(router)).toBe('/') // still fading
    fireEvent.transitionEnd(main, { propertyName: 'opacity' }) // a child's or another property's end is not the cue
    expect(at(router)).toBe('/')
    fireEvent.transitionEnd(main, { propertyName: 'background-color' })
    expect(at(router)).toBe(SIGN_IN_PATH)
    expect(router.state.historyAction).toBe('REPLACE')
    expect(router.state.location.state).toEqual(FROM_INTRO) // the hand-over (decision 60)
  })

  it('leaves after the fallback delay when no transition end arrives', async () => {
    vi.useFakeTimers()
    const router = open()
    await skip()
    act(() => void vi.advanceTimersByTime(LEAVE_FALLBACK_MS - 1))
    expect(at(router)).toBe('/')
    act(() => void vi.advanceTimersByTime(1))
    expect(at(router)).toBe(SIGN_IN_PATH)
  })

  it('when the visitor skips, hands over the same way; under reduced motion at once', async () => {
    document.documentElement.dataset.reducedMotion = 'true'
    const router = open()
    await skip()
    expect(at(router)).toBe(SIGN_IN_PATH)
  })

  it.each(['reduced-motion', 'no-webgl', 'save-data', 'disabled-by-param'] as const)(
    'with a static decision (%s) shows the emblem at rest and waits for "Davom etish", never redirecting',
    async (reason) => {
      policy.decision = { mode: 'static', reason, webgl: reason !== 'no-webgl' }
      probe.mark = null // the static composition does not mark the page
      const router = open()
      expect(probe.mounted).toBe(1)
      expect(probe.props?.slot).toBe(screen.getByTestId('intro-slot'))
      await act(async () => undefined)
      expect(at(router)).toBe('/')
      const main = screen.getByRole('main')
      expect(main.dataset.introMode).toBe('static')
      fireEvent.click(screen.getByRole('button', { name: 'Davom etish' }))
      expect(main.hasAttribute('data-leaving')).toBe(true)
      expect((screen.getByRole('button', { name: 'Davom etish' }) as HTMLButtonElement).disabled).toBe(true)
      fireEvent.transitionEnd(main, { propertyName: 'background-color' })
      expect(at(router)).toBe(SIGN_IN_PATH)
      expect(router.state.historyAction).toBe('REPLACE')
    },
  )

  it('offers no continue button while the full sequence runs (the intro has its own skip)', () => {
    open()
    expect(screen.queryByRole('button', { name: 'Davom etish' })).toBeNull()
  })

  it('plays for a signed-in visitor too, then goes to their home', async () => {
    auth.state = { user: { username: 'tahlilchi' }, loading: false }
    document.documentElement.dataset.reducedMotion = 'true' // leave at once, to keep the test short
    const router = open()
    expect(probe.mounted).toBe(1)
    expect(at(router)).toBe('/')
    await endNaturally()
    expect(at(router)).toBe(HOME)
    expect(router.state.location.state).toEqual(FROM_INTRO) // the workspace knows it came from the intro
  })

  it('a signed-in visitor continuing from the static composition goes to their home', () => {
    auth.state = { user: { username: 'tahlilchi' }, loading: false }
    policy.decision = { mode: 'static', reason: 'reduced-motion', webgl: true }
    probe.mark = null
    document.documentElement.dataset.reducedMotion = 'true'
    const router = open()
    expect(at(router)).toBe('/')
    fireEvent.click(screen.getByRole('button', { name: 'Davom etish' }))
    expect(at(router)).toBe(HOME)
  })

  it('does not wait for the session: the intro plays while it is still loading', () => {
    auth.state = { user: null, loading: true }
    const router = open()
    expect(probe.mounted).toBe(1)
    expect(at(router)).toBe('/')
  })

  it('when the intro gives up before it played (slow load, engine failure), the emblem stays with "Davom etish"', async () => {
    probe.mark = 'loading'
    const router = open()
    expect(screen.queryByRole('button', { name: 'Davom etish' })).toBeNull()
    await finish()
    expect(at(router)).toBe('/')
    const main = screen.getByRole('main')
    expect(main.hasAttribute('data-leaving')).toBe(false)
    document.documentElement.dataset.reducedMotion = 'true'
    fireEvent.click(screen.getByRole('button', { name: 'Davom etish' }))
    expect(at(router)).toBe(SIGN_IN_PATH)
  })

  it('a skip while the engine is still loading hands over: the visitor asked', async () => {
    probe.mark = 'loading'
    const router = open()
    await skip()
    const main = screen.getByRole('main')
    expect(main.hasAttribute('data-leaving')).toBe(true)
    fireEvent.transitionEnd(main, { propertyName: 'background-color' })
    expect(at(router)).toBe(SIGN_IN_PATH)
  })

  it('an end part-way through the sequence without input (engine failure) leaves the emblem at rest', async () => {
    const router = open()
    fireEvent.keyDown(window, { key: 'Shift' }) // input long before the end is not a skip
    const start = performance.now()
    vi.spyOn(performance, 'now').mockReturnValue(start + 3000)
    await finish()
    expect(at(router)).toBe('/')
    expect(screen.getByRole('main').hasAttribute('data-leaving')).toBe(false)
    expect(screen.getByRole('button', { name: 'Davom etish' })).toBeTruthy()
  })

  it('a sequence that moved from loading to playing and ran its length hands over', async () => {
    probe.mark = 'loading'
    const router = open()
    await act(async () => {
      document.documentElement.dataset.intro = 'playing'
    })
    await endNaturally()
    expect(screen.getByRole('main').hasAttribute('data-leaving')).toBe(true)
    fireEvent.transitionEnd(screen.getByRole('main'), { propertyName: 'background-color' })
    expect(at(router)).toBe(SIGN_IN_PATH)
  })
})
