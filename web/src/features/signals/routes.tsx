/**
 * Routes of this workspace area (owned by the area's implementer). Paths are relative to the workspace layout.
 * Replace PendingArea with lazy-loaded pages; keep the exported name and the paths.
 */
import type { RouteObject } from 'react-router'
import { PendingArea } from '../../workspace/PendingArea'

export const signalsRoutes: RouteObject[] = [
  { path: 'signallar', element: <PendingArea title="Signallar navbati" /> },
  { path: 'signallar/:signalId', element: <PendingArea title="Signal tafsiloti" /> },
]
