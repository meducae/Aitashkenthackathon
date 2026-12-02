/**
 * Routes of this workspace area (owned by the area's implementer). Paths are relative to the workspace layout.
 * Replace PendingArea with lazy-loaded pages; keep the exported name and the paths.
 */
import type { RouteObject } from 'react-router'
import { PendingArea } from '../../workspace/PendingArea'

export const casesRoutes: RouteObject[] = [
  { path: 'tekshiruvlar', element: <PendingArea title="Tekshiruvlar" /> },
  { path: 'tekshiruvlar/:caseId', element: <PendingArea title="Tekshiruv" /> },
]
