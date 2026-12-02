/**
 * Routes of the essential goods area. `ready` stays false until the regulatory and observation APIs are merged and the
 * screens are verified against real data.
 */
import type { RouteObject } from 'react-router'
import { EntryRoute, GoodsRoute } from './pages'

export const ready = false

export const goodsRoutes: RouteObject[] = [
  { path: 'tovarlar', element: <GoodsRoute /> },
  { path: 'tovarlar/:productId', element: <EntryRoute /> },
]
