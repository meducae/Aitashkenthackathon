// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { createMemoryRouter, Outlet, RouterProvider } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import '../design-system/testing/render'
import { RouteError } from '../workspace/RouteError'
import { routes } from './router'

describe('routes', () => {
  it('sends the old public method page to the method in Ma’lumot va metodologiya (decision 50)', () => {
    const method = routes.find((r) => r.path === '/metodologiya')
    expect(method?.element).toMatchObject({ props: { to: '/manbalar?tab=usul', replace: true } })
    // No public page of its own any more: only the design kit stays under the public chrome.
    const publicChildren = routes.find((r) => r.children && r.path === undefined && r.children.some((c) => c.path === '/dizayn'))
    expect(publicChildren?.children?.map((c) => c.path)).toEqual(['/dizayn'])
  })
})

describe('workspace errors', () => {
  it('wraps every workspace view in an error boundary that keeps the workspace layout', () => {
    const workspace = routes.find((r) => r.children?.some((c) => c.errorElement))
    const boundary = workspace?.children?.find((c) => c.errorElement)
    expect(boundary?.path).toBeUndefined()
    expect(boundary?.children?.some((c) => c.path === '/ish')).toBe(true)
    expect(boundary?.children?.some((c) => c.path === 'grafik')).toBe(true)
  })

  it('shows a view’s error in its place with a reload, never React Router’s developer page', async () => {
    const Boom = () => {
      throw new Error('Value is undefined')
    }
    const router = createMemoryRouter(
      [
        {
          element: (
            <div>
              <nav>Bo‘limlar</nav>
              <Outlet />
            </div>
          ),
          children: [{ errorElement: <RouteError />, children: [{ path: '/x', element: <Boom /> }] }],
        },
      ],
      { initialEntries: ['/x'] },
    )
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    try {
      render(<RouterProvider router={router} />)
      expect(await screen.findByRole('alert')).toBeTruthy()
      expect(screen.getByText('Bo‘limlar')).toBeTruthy()
      expect(screen.getByRole('button', { name: 'Qayta yuklash' })).toBeTruthy()
      expect(screen.getByText(/Value is undefined/)).toBeTruthy()
      expect(screen.queryByText(/Unexpected Application Error/)).toBeNull()
    } finally {
      spy.mockRestore()
    }
  })
})
