// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cameFromEntry, FROM_INTRO, FROM_SIGN_IN } from '../app/introHandover'
import { footer, PRODUCT_NAME } from '../content'
import { RAIL_COLLAPSED_KEY } from '../workspace/railPrefs'
import { LEAVE_FALLBACK_MS, LoginPage } from './LoginPage'

vi.mock('../intro/introPolicy', () => ({
  readIntroEnvironment: () => ({ search: '', isDev: false, reducedMotion: false, saveData: false, webgl: false }),
}))
const auth = vi.hoisted(() => ({ user: null as object | null, signIn: (() => undefined) as (...args: unknown[]) => unknown }))
vi.mock('../app/auth', () => ({ useAuth: () => ({ user: auth.user, can: () => true, signIn: auth.signIn }) }))
const loader = vi.hoisted(() => ({ preloadWorkspace: vi.fn(async () => undefined) }))
vi.mock('../app/workspaceLoader', () => loader)

function open(state?: unknown) {
  const router = createMemoryRouter(
    [
      { path: '/kirish', element: <LoginPage /> },
      { path: '*', element: <p>uy</p> },
    ],
    { initialEntries: [{ pathname: '/kirish', state }] },
  )
  render(<RouterProvider router={router} />)
  return router
}

afterEach(() => {
  cleanup()
  auth.user = null
  auth.signIn = () => undefined
  delete document.documentElement.dataset.reducedMotion
  localStorage.removeItem(RAIL_COLLAPSED_KEY)
  loader.preloadWorkspace.mockClear()
  vi.useRealTimers()
})

function submit() {
  auth.signIn = async () => ({ permissions: ['market.read'] }) // a real home, not back to /kirish
  fireEvent.change(screen.getByLabelText('Foydalanuvchi nomi'), { target: { value: 'tahlilchi' } })
  fireEvent.change(screen.getByLabelText('Parol'), { target: { value: 'parol' } })
  fireEvent.click(screen.getByRole('button', { name: 'Kirish' }))
}

/** Signs in under reduced motion, which goes on at once, and waits for the workspace. */
async function signInAs(router: ReturnType<typeof open>) {
  document.documentElement.dataset.reducedMotion = 'true'
  submit()
  await waitFor(() => expect(router.state.location.pathname).not.toBe('/kirish'))
}

/** Signs in with motion and waits for the exit to start. */
async function signInLeaving() {
  submit()
  const page = screen.getByRole('main').parentElement as HTMLElement
  await waitFor(() => expect(page.dataset.leaving).toBe('true'))
  return page
}

describe('LoginPage', () => {
  it('shows the emblem at rest beside the form, with its credit, and the disclaimer under the form', () => {
    open()
    const emblem = screen.getByRole('complementary', { name: 'Davlat gerbi' })
    expect(within(emblem).getByTestId('emblem-rest')).toBeTruthy()
    expect(emblem.textContent).toContain(footer.emblemCredit)
    expect(within(emblem).getByRole('link', { name: 'Manba' }).getAttribute('rel')).toBe('noreferrer')
    const form = screen.getByRole('main')
    expect(within(form).getByRole('heading', { level: 1, name: 'Ish maydoniga kirish' })).toBeTruthy()
    expect(form.textContent).toContain(PRODUCT_NAME)
    expect(form.textContent).toContain(footer.disclaimer)
  })

  it('sends a signed-in visitor on, as before, with no entry (nobody signed in here)', () => {
    auth.user = { username: 'tahlilchi' }
    const router = open()
    expect(router.state.location.pathname).not.toBe('/kirish')
    expect(router.state.location.state).toBeNull()
  })

  it('carries the intro hand-over on to the workspace after sign-in (decision 60)', async () => {
    const router = open(FROM_INTRO)
    await signInAs(router)
    expect(router.state.location.state).toEqual(FROM_INTRO)
  })

  it('enters from the sign-in when the visitor did not come from the intro', async () => {
    const router = open({ back: '/uzex' })
    await signInAs(router)
    expect(router.state.location.state).toEqual(FROM_SIGN_IN)
  })

  it('enters the workspace through an exit: the page fades, then goes on when the card’s fade ends (decision 60)', async () => {
    const router = open()
    const page = await signInLeaving()
    expect(router.state.location.pathname).toBe('/kirish')
    expect(page.dataset.rail).toBeUndefined()
    expect((screen.getByRole('button', { name: 'Kirish' }) as HTMLButtonElement).disabled).toBe(true) // no second sign-in
    const card = screen.getByRole('main')
    fireEvent.transitionEnd(page, { propertyName: 'opacity' }) // not the card's own
    fireEvent.transitionEnd(card, { propertyName: 'clip-path' }) // not its fade
    expect(router.state.location.pathname).toBe('/kirish')
    fireEvent.transitionEnd(card, { propertyName: 'opacity' })
    await waitFor(() => expect(router.state.location.pathname).not.toBe('/kirish'))
    expect(cameFromEntry(router.state.location.state)).toBe(true)
    expect(router.state.location.state).toEqual(FROM_SIGN_IN)
  })

  it('goes on after the fallback when no transition ends', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    const router = open()
    submit()
    await act(async () => {}) // the sign-in settles
    expect((screen.getByRole('main').parentElement as HTMLElement).dataset.leaving).toBe('true')
    await act(async () => void vi.advanceTimersByTime(LEAVE_FALLBACK_MS - 1))
    expect(router.state.location.pathname).toBe('/kirish')
    await act(async () => void vi.advanceTimersByTime(1))
    expect(router.state.location.pathname).not.toBe('/kirish')
    expect(router.state.location.state).toEqual(FROM_SIGN_IN)
  })

  it('starts loading the workspace as the sign-in starts, so it follows the exit without its loading splash', async () => {
    const router = open()
    expect(loader.preloadWorkspace).not.toHaveBeenCalled()
    await signInAs(router)
    expect(loader.preloadWorkspace).toHaveBeenCalledTimes(1)
  })

  it('narrows the stage to a folded rail when the workspace keeps its rail folded', async () => {
    localStorage.setItem(RAIL_COLLAPSED_KEY, '1')
    open()
    expect((await signInLeaving()).dataset.rail).toBe('folded')
  })

  it('stays, with a message, when the account has no workspace destination (no exit into nothing)', async () => {
    const router = open()
    auth.signIn = async () => ({ permissions: [] })
    fireEvent.change(screen.getByLabelText('Foydalanuvchi nomi'), { target: { value: 'mehmon' } })
    fireEvent.change(screen.getByLabelText('Parol'), { target: { value: 'parol' } })
    fireEvent.click(screen.getByRole('button', { name: 'Kirish' }))
    expect((await screen.findByRole('alert')).textContent).toBe('Bu hisobga ish maydonida ochiq bo‘lim yo‘q.')
    expect(router.state.location.pathname).toBe('/kirish')
    expect((screen.getByRole('main').parentElement as HTMLElement).dataset.leaving).toBeUndefined()
  })

  it('sends a failed sign-in nowhere and starts no exit', async () => {
    const router = open()
    auth.signIn = async () => {
      throw new Error('Login yoki parol noto‘g‘ri')
    }
    fireEvent.change(screen.getByLabelText('Foydalanuvchi nomi'), { target: { value: 'tahlilchi' } })
    fireEvent.change(screen.getByLabelText('Parol'), { target: { value: 'xato' } })
    fireEvent.click(screen.getByRole('button', { name: 'Kirish' }))
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(router.state.location.pathname).toBe('/kirish')
    expect((screen.getByRole('main').parentElement as HTMLElement).dataset.leaving).toBeUndefined()
  })

  it('a signed-in visitor sent on from the intro keeps the hand-over', () => {
    auth.user = { username: 'tahlilchi' }
    const router = open(FROM_INTRO)
    expect(router.state.location.state).toEqual(FROM_INTRO)
  })
})
