/**
 * Routes of the investigation hypotheses workspace (directive 07, README decision 16): a sub-route of a case,
 * entered from signals, episodes, essential goods, DNA, local markets and the case page. It has no navigation entry
 * of its own. `ready` stays false until the workspace is verified on a real stack.
 */
import type { RouteObject } from 'react-router'
import { HypothesesRoute } from './pages'

export const ready = false

export const hypothesesRoutes: RouteObject[] = [{ path: 'tekshiruvlar/:caseId/gipotezalar', element: <HypothesesRoute /> }]
