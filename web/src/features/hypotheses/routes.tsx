/**
 * Routes of the investigation hypotheses workspace (directive 07, README decision 16): a sub-route of a case,
 * entered from signals, episodes, essential goods, DNA, local markets and the case page. It has no navigation entry
 * of its own. The Replay mode, /qayta-korish (directive 11, decision 61), is hidden in the final round (docs/PRODUCT.md:
 * review's live verdict): the code stays and the route is reachable by URL, but `ready` is false, so the terminal's mode
 * switch lists it in development only (registry.ts) and no core screen links to it. It returns as a next stage.
 */
import type { RouteObject } from 'react-router'
import { HypothesesRoute, ReplayRoute } from './pages'

export const ready = false

export const hypothesesRoutes: RouteObject[] = [
  { path: 'tekshiruvlar/:caseId/gipotezalar', element: <HypothesesRoute /> },
  { path: 'qayta-korish', element: <ReplayRoute /> },
]
