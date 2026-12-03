/**
 * Routes of Fiskal cheklar and Chakana narxlar. Every section reads the real /api/v1/fiscal and /api/v1/retail
 * endpoints. `ready` is true: the user ordered both screens visible in the final («yashirin qolmasin», 2026-12-04
 * 00:25, decision 72), listed together in a data group of the navigation (workspace/nav.ts), never in a core group.
 * Their data stays labelled as it is: analyst-entered receipt samples on /cheklar (the authorized Soliq export awaits
 * access), and the synthetic demo_retail sample under «Namuna ma’lumot» on /chakana until an authorized retail export
 * exists. No core screen links to them.
 */
import type { RouteObject } from 'react-router'
import { FiscalRoute, RetailRoute } from './pages'

export const ready = true

/**
 * /chakana (Chakana narxlar, directive 09 §6) lives in this area's module and shares its `ready`. Navigation entries
 * and readiness are lead-owned glue (workspace/nav.ts, features/registry.ts).
 */
export const fiscalRoutes: RouteObject[] = [
  { path: 'cheklar', element: <FiscalRoute /> },
  { path: 'chakana', element: <RetailRoute /> },
]
