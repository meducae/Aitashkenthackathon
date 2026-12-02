/**
 * The route tree (lead-owned). Public pages keep the intro's dark theme; the workspace areas live under a guarded
 * layout with compact density. Each area exports its routes from src/features/<area>/routes.tsx, owned by its
 * implementer, so this file does not change when an area lands.
 */
import { lazy } from 'react'
import { createBrowserRouter, Navigate, type RouteObject } from 'react-router'
import App from '../App'
import { adminRoutes } from '../features/admin/routes'
import { analystRoutes } from '../features/analyst/routes'
import { casesRoutes } from '../features/cases/routes'
import { enterprisesRoutes } from '../features/enterprises/routes'
import { explanationRoutes } from '../features/explanation/routes'
import { fiscalRoutes } from '../features/fiscal/routes'
import { goodsRoutes } from '../features/goods/routes'
import { localRoutes } from '../features/local/routes'
import { monitoringRoutes } from '../features/monitoring/routes'
import { simulatorRoutes } from '../features/simulator/routes'
import { sourcesRoutes } from '../features/sources/routes'
import { uzexRoutes } from '../features/uzex/routes'
import { DesignPageLazy } from '../pages/DesignPageLazy'
import { HomePage } from '../pages/HomePage'
import { MethodPage } from '../pages/MethodPage'
import { WorkspaceHome } from '../workspace/WorkspaceHome'
import { Boot } from './Boot'

// The workspace (providers, guard, shell) and the login page load lazily so the public intro page stays light.
const WorkspaceRoot = lazy(() => import('../workspace/WorkspaceRoot'))
const LoginPage = lazy(() => import('../pages/LoginPage').then((m) => ({ default: m.LoginPage })))

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <App />,
    children: [
      { index: true, element: <HomePage /> },
      { path: 'metodologiya', element: <MethodPage /> },
      { path: 'dizayn', element: <DesignPageLazy /> },
    ],
  },
  {
    path: '/kirish',
    element: (
      <Boot>
        <LoginPage />
      </Boot>
    ),
  },
  {
    element: (
      <Boot>
        <WorkspaceRoot />
      </Boot>
    ),
    children: [
      { path: '/ish', element: <WorkspaceHome /> },
      ...monitoringRoutes,
      ...uzexRoutes,
      ...goodsRoutes,
      ...enterprisesRoutes,
      ...explanationRoutes,
      ...localRoutes,
      ...simulatorRoutes,
      ...casesRoutes,
      ...analystRoutes,
      ...sourcesRoutes,
      ...fiscalRoutes,
      ...adminRoutes,
      // Routes of the first plan keep working.
      { path: '/bozor', element: <Navigate to="/monitoring" replace /> },
      { path: '/tahlil', element: <Navigate to="/uzex" replace /> },
      { path: '/signallar', element: <Navigate to="/monitoring" replace /> },
      { path: '/signallar/:signalId', element: <Navigate to="/monitoring" replace /> },
      { path: '/mahsulot/:key', element: <Navigate to="/tovarlar" replace /> },
      { path: '/sotuvchi/:inn', element: <Navigate to="/korxonalar" replace /> },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
]

export function createAppRouter() {
  return createBrowserRouter(routes)
}
