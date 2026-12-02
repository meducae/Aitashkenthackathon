/**
 * Routes of this workspace area (owned by the area's session). Paths are relative to the workspace layout.
 * Replace PendingArea with lazy-loaded pages and set `ready = true` only when every screen here shows real computed
 * results: production navigation lists an area only when it is ready.
 */
import type { RouteObject } from 'react-router'
import { PendingArea } from '../../workspace/PendingArea'

export const ready = false

export const enterprisesRoutes: RouteObject[] = [
  { path: 'korxonalar', element: <PendingArea title="Korxonalar va Market DNA" /> },
  { path: 'korxonalar/:entityId', element: <PendingArea title="Market DNA profili" /> },
]
