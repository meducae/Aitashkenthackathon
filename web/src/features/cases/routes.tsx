/**
 * Routes of the investigation workspace (/tekshiruvlar). `ready` stays false until the queue and the case page are
 * verified against the real snapshot at 1440, 768 and 390 px.
 */
import type { RouteObject } from 'react-router'
import { CaseRoute, CasesRoute } from './pages'

export const ready = false

export const casesRoutes: RouteObject[] = [
  { path: 'tekshiruvlar', element: <CasesRoute /> },
  { path: 'tekshiruvlar/:caseId', element: <CaseRoute /> },
]
