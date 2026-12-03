/**
 * The route tree (lead-owned). Public pages keep the intro's dark theme; the workspace areas live under a guarded
 * layout with compact density. Each area exports its routes from src/features/<area>/routes.tsx, owned by its
 * implementer, so this file does not change when an area lands.
 */
import { createBrowserRouter, Navigate, type RouteObject } from 'react-router'
import App from '../App'
import { adminRoutes } from '../features/admin/routes'
import { analystRoutes } from '../features/analyst/routes'
import { casesRoutes } from '../features/cases/routes'
import { enterprisesRoutes } from '../features/enterprises/routes'
import { explanationRoutes } from '../features/explanation/routes'
import { fiscalRoutes } from '../features/fiscal/routes'
import { goodsRoutes } from '../features/goods/routes'
import { hypothesesRoutes } from '../features/hypotheses/routes'
import { localRoutes } from '../features/local/routes'
import { monitoringRoutes } from '../features/monitoring/routes'
import { simulatorRoutes } from '../features/simulator/routes'
import { sourcesRoutes } from '../features/sources/routes'
import { heatmapRoutes } from '../features/heatmap/routes'
import { terminalRoutes } from '../features/terminal/routes'
import { uzexRoutes } from '../features/uzex/routes'
import { DesignPageLazy } from '../pages/DesignPageLazy'
import { IntroPage } from '../pages/IntroPage'
import { RouteError } from '../workspace/RouteError'
import { WorkspaceNotFoundRoute } from '../workspace/WorkspaceNotFoundRoute'
import { LoginPageLazy, WorkspaceHomeLazy, WorkspaceRootLazy } from './lazyRoots'

/** The workspace's views, under its guarded layout and error boundary. */
const workspaceViews: RouteObject[] = [
  { path: '/ish', element: <WorkspaceHomeLazy /> },
  ...monitoringRoutes,
  ...terminalRoutes,
  ...heatmapRoutes,
  ...uzexRoutes,
  ...goodsRoutes,
  ...enterprisesRoutes,
  ...explanationRoutes,
  ...localRoutes,
  ...simulatorRoutes,
  ...casesRoutes,
  ...hypothesesRoutes,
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
  // Hypotheses belong to a case (tekshiruvlar/:caseId/gipotezalar): the bare address opens the cases.
  { path: '/gipotezalar', element: <Navigate to="/tekshiruvlar" replace /> },
]

/**
 * An unknown address under a section the views serve (an old link, a mistyped page) gets the workspace's not-found
 * page inside the shell, not the public intro (directive 14 §8, D1): one `<section>/*` route per section, which every
 * real route of the section outranks. Other unknown addresses keep the public fallback below.
 */
const workspaceNotFound: RouteObject[] = [
  ...new Set(workspaceViews.flatMap((route) => (route.path ? [route.path.replace(/^\//, '').split('/')[0]] : []))),
].map((section) => ({
  path: `${section}/*`,
  element: <WorkspaceNotFoundRoute />,
}))

export const routes: RouteObject[] = [
  // `/` plays the State Emblem intro on every load, then hands over to the sign-in page or home (decisions 50, 55).
  { path: '/', element: <IntroPage /> },
  // The method lives in the workspace's Ma’lumot va metodologiya, generated from the running detector (decision 50).
  { path: '/metodologiya', element: <Navigate to="/manbalar?tab=usul" replace /> },
  {
    element: <App />,
    children: [{ path: '/dizayn', element: <DesignPageLazy /> }],
  },
  {
    path: '/kirish',
    element: <LoginPageLazy />,
  },
  {
    element: <WorkspaceRootLazy />,
    children: [
      {
        // An error in one view stays in that view, inside the workspace layout, with a reload (RouteError).
        errorElement: <RouteError />,
        children: [...workspaceViews, ...workspaceNotFound],
      },
    ],
  },
  // Any other unknown address: the public start.
  { path: '*', element: <Navigate to="/" replace /> },
]

export function createAppRouter() {
  return createBrowserRouter(routes)
}
