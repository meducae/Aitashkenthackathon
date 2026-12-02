/**
 * Routes of this workspace area (owned by the area's implementer). Paths are relative to the workspace layout.
 * Replace PendingArea with lazy-loaded pages; keep the exported name and the paths.
 */
import type { RouteObject } from 'react-router'
import { PendingArea } from '../../workspace/PendingArea'

export const analystRoutes: RouteObject[] = [
  { path: 'ai-analyst', element: <PendingArea title="AI tahlilchi" /> },
  { path: 'ai-analyst/:sessionId', element: <PendingArea title="AI tahlilchi" /> },
]
