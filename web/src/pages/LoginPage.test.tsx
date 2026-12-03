// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FROM_INTRO } from '../app/introHandover'
import { footer, PRODUCT_NAME } from '../content'
import { LoginPage } from './LoginPage'

vi.mock('../intro/introPolicy', () => ({
  readIntroEnvironment: () => ({ search: '', isDev: false, reducedMotion: false, saveData: false, webgl: false }),
}))
const auth = vi.hoisted(() => ({ user: null as object | null, signIn: (() => undefined) as (...args: unknown[]) => unknown }))
vi.mock('../app/auth', () => ({ useAuth: () => ({ user: auth.user, can: () => true, signIn: auth.signIn }) }))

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
})

async function signInAs(router: ReturnType<typeof open>) {
  auth.signIn = async () => ({ permissions: ['market.read'] }) // a real home, not back to /kirish
  fireEvent.change(screen.getByLabelText('Foydalanuvchi nomi'), { target: { value: 'tahlilchi' } })
  fireEvent.change(screen.getByLabelText('Parol'), { target: { value: 'parol' } })
  fireEvent.click(screen.getByRole('button', { name: 'Kirish' }))
  await waitFor(() => expect(router.state.location.pathname).not.toBe('/kirish'))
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

  it('sends a signed-in visitor on, as before', () => {
    auth.user = { username: 'tahlilchi' }
    const router = open()
    expect(router.state.location.pathname).not.toBe('/kirish')
  })

  it('carries the intro hand-over on to the workspace after sign-in (decision 60)', async () => {
    const router = open(FROM_INTRO)
    await signInAs(router)
    expect(router.state.location.state).toEqual(FROM_INTRO)
  })

  it('carries nothing when the visitor did not come from the intro', async () => {
    const router = open({ back: '/uzex' })
    await signInAs(router)
    expect(router.state.location.state).toBeNull()
  })

  it('a signed-in visitor sent on from the intro keeps the hand-over', () => {
    auth.user = { username: 'tahlilchi' }
    const router = open(FROM_INTRO)
    expect(router.state.location.state).toEqual(FROM_INTRO)
  })
})
