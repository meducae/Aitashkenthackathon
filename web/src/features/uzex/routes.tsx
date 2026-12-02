/**
 * Routes of the UZEX surveillance area. `ready` stays false until the matrix shows real computed results from the
 * merged surveillance API (production navigation lists an area only when it is ready).
 */
import type { RouteObject } from 'react-router'
import { SeriesRoute, UzexRoute } from './pages'

export const ready = false

export const uzexRoutes: RouteObject[] = [
  { path: 'uzex', element: <UzexRoute /> },
  { path: 'uzex/:entityId', element: <SeriesRoute /> },
]
