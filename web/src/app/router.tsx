/**
 * The route tree (lead-owned). Public pages keep the intro's dark theme; the workspace areas live under a guarded
 * layout with compact density. Each area exports its routes from src/features/<area>/routes.tsx, owned by its
 * implementer, so this file does not change when an area lands.
 */
import { lazy, Suspense } from 'react'
import { createBrowserRouter, Navigate, type RouteObject } from 'react-router'
import App from '../App'
import { adminRoutes } from '../features/admin/routes'
import { analystRoutes } from '../features/analyst/routes'
import { casesRoutes } from '../features/cases/routes'
import { fiscalRoutes } from '../features/fiscal/routes'
import { marketRoutes } from '../features/market/routes'
import { signalsRoutes } from '../features/signals/routes'
import { sourcesRoutes } from '../features/sources/routes'
import { HomePage } from '../pages/HomePage'
import { LoginPage } from '../pages/LoginPage'
import { MethodPage } from '../pages/MethodPage'
import { WorkspaceHome } from '../workspace/WorkspaceHome'
import { WorkspaceLayout } from '../workspace/WorkspaceLayout'
import { RequireAuth } from './auth'

// The icon sheet is large; load it only on /dizayn so the home page and intro stay light.
const DesignPage = lazy(() => import('../pages/DesignPage').then((m) => ({ default: m.DesignPage })))

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <App />,
    children: [
      { index: true, element: <HomePage /> },
      { path: 'metodologiya', element: <MethodPage /> },
      {
        path: 'dizayn',
        element: (
          <Suspense fallback={<main id="main" className="page" />}>
            <DesignPage />
          </Suspense>
        ),
      },
    ],
  },
  { path: '/kirish', element: <LoginPage /> },
  {
    element: (
      <RequireAuth>
        <WorkspaceLayout />
      </RequireAuth>
    ),
    children: [
      { path: '/ish', element: <WorkspaceHome /> },
      ...marketRoutes,
      ...signalsRoutes,
      ...casesRoutes,
      ...analystRoutes,
      ...fiscalRoutes,
      ...sourcesRoutes,
      ...adminRoutes,
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
]

export function createAppRouter() {
  return createBrowserRouter(routes)
}
