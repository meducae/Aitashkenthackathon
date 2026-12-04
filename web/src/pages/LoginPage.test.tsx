// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cameFromEntry, FROM_INTRO, FROM_SIGN_IN } from '../app/introHandover'
import { definition, footer, PRODUCT_NAME } from '../content'
import { RAIL_COLLAPSED_KEY } from '../workspace/railPrefs'
import { JUDGES_PATH, LEAVE_FALLBACK_MS, LoginPage, type JudgePersona } from './LoginPage'

vi.mock('../intro/introPolicy', () => ({
  readIntroEnvironment: () => ({ search: '', isDev: false, reducedMotion: false, saveData: false, webgl: false }),
}))
const auth = vi.hoisted(() => ({
  user: null as object | null,
  signIn: (() => undefined) as (...args: unknown[]) => unknown,
  signInAsJudge: (() => undefined) as (...args: unknown[]) => unknown,
}))
vi.mock('../app/auth', () => ({
  useAuth: () => ({ user: auth.user, can: () => true, signIn: auth.signIn, signInAsJudge: auth.signInAsJudge }),
}))
// The judge personas endpoint: 404 (off) unless a test offers personas.
const judgesApi = vi.hoisted(() => ({ getJson: vi.fn() }))
vi.mock('../api/client', async (importOriginal) => ({ ...(await importOriginal<typeof import('../api/client')>()), getJson: judgesApi.getJson }))
const loader = vi.hoisted(() => ({ preloadWorkspace: vi.fn(async () => undefined) }))
vi.mock('../app/workspaceLoader', () => loader)
const ticker = vi.hoisted(() => ({ prefetchMarketWatch: vi.fn(async () => undefined) }))
vi.mock('../features/ticker/api', () => ticker)

function open(state?: unknown) {
  const router = createMemoryRouter(
    [
      { path: '/kirish', element: <LoginPage /> },
      { path: '*', element: <p>uy</p> },
    ],
    { initialEntries: [{ pathname: '/kirish', state }] },
  )
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return router
}

beforeEach(() => {
  judgesApi.getJson.mockRejectedValue(new Error('404'))
})

afterEach(() => {
  cleanup()
  auth.user = null
  auth.signIn = () => undefined
  auth.signInAsJudge = () => undefined
  judgesApi.getJson.mockReset()
  delete document.documentElement.dataset.reducedMotion
  localStorage.removeItem(RAIL_COLLAPSED_KEY)
  loader.preloadWorkspace.mockClear()
  ticker.prefetchMarketWatch.mockClear()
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

  it('says what the product is and names its data classes with the labels every screen shows', () => {
    open()
    const form = screen.getByRole('main')
    expect(form.textContent).toContain(definition)
    const classes = within(form).getByTestId('data-classes').textContent ?? ''
    for (const label of ['Kuzatilgan · ochiq manba', 'Sintetik baholash', 'Simulyatsiya']) expect(classes).toContain(label)
    expect(classes).toContain('Sinflar aralashtirilmaydi.')
    // The organizer's sample is synthetic evaluation, never «Namuna ma’lumot» and never retail.
    expect(classes).not.toContain('Namuna ma’lumot')
    expect(classes).not.toMatch(/chakana/i)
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

  it('starts the first screen’s market read model during the exit once the sign-in grants market data (review R3)', async () => {
    const router = open()
    expect(ticker.prefetchMarketWatch).not.toHaveBeenCalled()
    await signInAs(router)
    await waitFor(() => expect(ticker.prefetchMarketWatch).toHaveBeenCalledTimes(1))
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

  it('shows no judge panel where the deployment does not offer it (404, decision 51)', async () => {
    open()
    await waitFor(() => expect(judgesApi.getJson).toHaveBeenCalledWith(JUDGES_PATH))
    expect(screen.queryByRole('heading', { name: 'Hakamlar uchun' })).toBeNull()
  })

  it('offers the judge personas first, one button per role, and enters the workspace like a sign-in (decisions 51, 60)', async () => {
    const persona = (role: string, role_name: string): JudgePersona => ({
      role,
      role_name,
      username: `hakam_${role}`,
      display_name: `${role_name} (hakam, to‘qima shaxs)`,
      description: `${role_name} rolining barcha imkoniyatlari`,
      fictional: true,
      note_uz: 'To‘qima shaxs: hakamlar uchun namoyish hisobi, haqiqiy xodim emas.',
    })
    judgesApi.getJson.mockResolvedValue([persona('analyst', 'Tahlilchi'), persona('admin', 'Administrator')])
    const signInAsJudge = vi.fn(async () => ({ permissions: ['market.read'] }))
    auth.signInAsJudge = signInAsJudge
    document.documentElement.dataset.reducedMotion = 'true'
    const router = open()
    const panel = (await screen.findByRole('heading', { name: 'Hakamlar uchun' })).closest('section') as HTMLElement
    const buttons = within(panel).getAllByRole('button')
    // The role and what it can do; no "fictional" wording on the page (the user's order) and no password field.
    expect(buttons.map((b) => b.textContent)).toEqual([
      'TahlilchiTahlilchi rolining barcha imkoniyatlari',
      'AdministratorAdministrator rolining barcha imkoniyatlari',
    ])
    expect(screen.getByRole('main').textContent).not.toMatch(/to‘qima/i)
    expect(within(panel).queryByLabelText('Parol')).toBeNull()
    // The buttons come first; the password form follows under its own heading.
    const form = screen.getByRole('form', { name: 'Login va parol bilan kirish' })
    expect(panel.compareDocumentPosition(form) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    fireEvent.click(within(panel).getByRole('button', { name: /^Tahlilchi/ }))
    await waitFor(() => expect(router.state.location.pathname).not.toBe('/kirish'))
    expect(signInAsJudge).toHaveBeenCalledWith('analyst')
    expect(router.state.location.state).toEqual(FROM_SIGN_IN)
  })

  it('states a failed judge sign-in beside the judge buttons', async () => {
    judgesApi.getJson.mockResolvedValue([
      { role: 'analyst', role_name: 'Tahlilchi', username: 'h', display_name: 'h', description: 'd', fictional: true, note_uz: '' },
    ])
    auth.signInAsJudge = async () => {
      throw new Error('Juda ko‘p urinish')
    }
    const router = open()
    const panel = (await screen.findByRole('heading', { name: 'Hakamlar uchun' })).closest('section') as HTMLElement
    fireEvent.click(within(panel).getByRole('button', { name: /^Tahlilchi/ }))
    expect((await within(panel).findByRole('alert')).textContent).toBeTruthy()
    expect(router.state.location.pathname).toBe('/kirish')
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
