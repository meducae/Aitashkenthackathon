// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { createMemoryRouter, matchRoutes, Outlet, RouterProvider } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import '../design-system/testing/render'
import { NAV } from '../workspace/nav'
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

describe('unknown addresses (directive 14 §8, D1)', () => {
  const leaf = (path: string) => matchRoutes(routes, path)?.at(-1)?.route
  const inWorkspace = (path: string) => matchRoutes(routes, path)?.some((m) => m.route.errorElement) === true

  it('answers an unknown address under any workspace section inside the workspace, below every real route', () => {
    const sections = [...NAV.flatMap((g) => g.items).map((item) => item.to), '/ish', '/issiqlik', '/qayta-korish']
    for (const section of sections) {
      const path = `${section}/yoq/sahifa`
      expect([leaf(path)?.path, inWorkspace(path)], path).toEqual([`${section.slice(1)}/*`, true])
    }
    expect(leaf('/grafik')?.path).toBe('grafik')
    expect(leaf('/uzex/davr')?.path).toBe('uzex/davr')
    expect(leaf('/uzex/E1')?.path).toBe('uzex/:entityId')
    expect(leaf('/tekshiruvlar/T1/gipotezalar')?.path).toBe('tekshiruvlar/:caseId/gipotezalar')
    expect(leaf('/tekshiruvlar/T1/yoq')?.path).toBe('tekshiruvlar/*')
  })

  it('keeps the public fallback for every other unknown address', () => {
    for (const path of ['/no-such-route', '/xyz/abc']) {
      expect(leaf(path)?.path).toBe('*')
      expect(inWorkspace(path)).toBe(false)
      expect(leaf(path)?.element).toMatchObject({ props: { to: '/', replace: true } })
    }
  })

  it('opens the cases for the bare hypotheses address', () => {
    expect(leaf('/gipotezalar')?.element).toMatchObject({ props: { to: '/tekshiruvlar', replace: true } })
    expect(inWorkspace('/gipotezalar')).toBe(true)
  })
})

