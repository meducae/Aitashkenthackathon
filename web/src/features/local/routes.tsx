/**
 * Routes of the local markets area (session atlas). The page and its map load lazily; MapLibre is reachable only from
 * the map chunk. `ready` is true: the screen runs on the district observations endpoint with lineage and passed its
 * browser acceptance on the live demo (docs/design/NARX-NAZORATI.md §9.2).
 */
import type { RouteObject } from 'react-router'
import { LocalMarketsRoute } from './pages'

export const ready = true

export const localRoutes: RouteObject[] = [{ path: 'hududlar', element: <LocalMarketsRoute /> }]
