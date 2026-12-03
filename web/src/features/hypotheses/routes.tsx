/**
 * Routes of the investigation hypotheses workspace (directive 07, README decision 16): a sub-route of a case,
 * entered from signals, episodes, essential goods, DNA, local markets and the case page. It has no navigation entry
 * of its own. The Replay mode, /qayta-korish (directive 11, decision 61), is reached by the shell's mode switch and
 * from an event. Both were verified on a real stack (PostgreSQL, the API and the built web app) and on the deployed demo,
 * so the area is ready: the terminal's Replay mode shows in production (registry.ts).
 */
import type { RouteObject } from 'react-router'
import { HypothesesRoute, ReplayRoute } from './pages'

export const ready = true

export const hypothesesRoutes: RouteObject[] = [
  { path: 'tekshiruvlar/:caseId/gipotezalar', element: <HypothesesRoute /> },
  { path: 'qayta-korish', element: <ReplayRoute /> },
]
