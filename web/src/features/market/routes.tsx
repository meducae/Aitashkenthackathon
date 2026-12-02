/**
 * Routes of this workspace area (owned by the area's implementer). Paths are relative to the workspace layout.
 * Replace PendingArea with lazy-loaded pages; keep the exported name and the paths.
 */
import type { RouteObject } from 'react-router'
import { PendingArea } from '../../workspace/PendingArea'

export const marketRoutes: RouteObject[] = [
  { path: 'bozor', element: <PendingArea title="Bozor sharhi" /> },
  { path: 'tahlil', element: <PendingArea title="Bozor tahlili" /> },
  { path: 'mahsulot/:productKey', element: <PendingArea title="Mahsulot tahlili" /> },
  { path: 'sotuvchi/:inn', element: <PendingArea title="Sotuvchi tahlili" /> },
]
