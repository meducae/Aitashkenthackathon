/**
 * Routes of Fiskal cheklar and Chakana narxlar. Every section reads the real /api/v1/fiscal and /api/v1/retail
 * endpoints. `ready` is false for the final (docs/PRODUCT.md, agreed with the user on 2026-12-03 at 22:35): neither area
 * has authorized data yet (analyst-entered receipt samples only; the synthetic demo_retail sample only), so production
 * navigation lists neither and homeFor never lands there. The code and both routes stay, reachable by URL; each is a
 * next stage.
 */
import type { RouteObject } from 'react-router'
import { FiscalRoute, RetailRoute } from './pages'

export const ready = false

/**
 * /chakana (Chakana narxlar, directive 09 §6) lives in this area's module and shares its `ready`. Navigation entries
 * and readiness are lead-owned glue (workspace/nav.ts, features/registry.ts).
 */
export const fiscalRoutes: RouteObject[] = [
  { path: 'cheklar', element: <FiscalRoute /> },
  { path: 'chakana', element: <RetailRoute /> },
]
