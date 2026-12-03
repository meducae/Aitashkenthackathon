/**
 * Routes of the investigation hypotheses workspace (directive 07, README decision 16): a sub-route of a case,
 * entered from signals, episodes, essential goods, DNA, local markets and the case page. It has no navigation entry
 * of its own. The Replay mode, /qayta-korish (directive 11, decision 61), is reached by the shell's mode switch and
 * from an event. `ready` stays false until both are verified on a real stack.
 */
import type { RouteObject } from 'react-router'
import { HypothesesRoute, ReplayRoute } from './pages'

export const ready = false

export const hypothesesRoutes: RouteObject[] = [
  { path: 'tekshiruvlar/:caseId/gipotezalar', element: <HypothesesRoute /> },
  { path: 'qayta-korish', element: <ReplayRoute /> },
]
