/**
 * Routes of the local markets area (session atlas). The page and its map load lazily; MapLibre is reachable only from
 * the map chunk. `ready` stays false until the district observations endpoint with lineage is deployed and the screen
 * is verified in the browser against it.
 */
import type { RouteObject } from 'react-router'
import { LocalMarketsRoute } from './pages'

export const ready = false

export const localRoutes: RouteObject[] = [{ path: 'hududlar', element: <LocalMarketsRoute /> }]
