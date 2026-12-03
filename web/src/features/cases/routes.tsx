/**
 * Routes of the investigation workspace (/tekshiruvlar): the queue and the case page (ready). 2026-12-03: checked on
 * the live demo through a judge persona, with no console errors.
 */
import type { RouteObject } from 'react-router'
import { CaseRoute, CasesRoute } from './pages'

export const ready = true

export const casesRoutes: RouteObject[] = [
  { path: 'tekshiruvlar', element: <CasesRoute /> },
  { path: 'tekshiruvlar/:caseId', element: <CaseRoute /> },
]
