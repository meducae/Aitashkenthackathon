// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { footer, PRODUCT_NAME } from '../content'
import { LoginPage } from './LoginPage'

vi.mock('../intro/introPolicy', () => ({
  readIntroEnvironment: () => ({ search: '', isDev: false, reducedMotion: false, saveData: false, webgl: false }),
}))
const auth = vi.hoisted(() => ({ user: null as object | null }))
vi.mock('../app/auth', () => ({ useAuth: () => ({ user: auth.user, can: () => true, signIn: vi.fn() }) }))

function open() {
  const router = createMemoryRouter(
    [
      { path: '/kirish', element: <LoginPage /> },
      { path: '*', element: <p>uy</p> },
    ],
    { initialEntries: ['/kirish'] },
  )
  render(<RouterProvider router={router} />)
  return router
}

afterEach(() => {
  cleanup()
  auth.user = null
})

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
})
