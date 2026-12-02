/**
 * Routes of this workspace area (owned by the area's implementer). Paths are relative to the workspace layout.
 * Replace PendingArea with lazy-loaded pages and set `ready = true` only when every screen here shows real computed
 * results; keep the exported names and the paths.
 */
import type { RouteObject } from 'react-router'
import { PendingArea } from '../../workspace/PendingArea'

export const ready = false

export const analystRoutes: RouteObject[] = [
  { path: 'ai-analyst', element: <PendingArea title="AI tahlilchi" /> },
  { path: 'ai-analyst/:sessionId', element: <PendingArea title="AI tahlilchi" /> },
]
