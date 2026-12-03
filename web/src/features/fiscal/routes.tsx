/**
 * Routes of Fiskal cheklar. Every section reads the real /api/v1/fiscal endpoints. `ready` follows decision 34: the
 * workspace with real receipts, and a path without receipts showing the synthetic sample under its banner (decision
 * 53, the export awaiting access), were verified in a real browser on an isolated stack at 1440, 768 and 390 px on
 * 2026-12-03; it does not wait for full data coverage.
 */
import type { RouteObject } from 'react-router'
import { FiscalRoute, RetailRoute } from './pages'

export const ready = true

/**
 * /chakana (Chakana narxlar, directive 09 §6) lives in this area's module until the lead adds its navigation entry and
 * readiness (lead-owned glue: workspace/nav.ts, features/registry.ts).
 */
export const fiscalRoutes: RouteObject[] = [
  { path: 'cheklar', element: <FiscalRoute /> },
  { path: 'chakana', element: <RetailRoute /> },
]
