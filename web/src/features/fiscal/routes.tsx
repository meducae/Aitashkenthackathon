/**
 * Routes of Fiskal cheklar. Every section reads the real /api/v1/fiscal endpoints. `ready` follows decision 34: the
 * honest partial state (intake-first with no receipts, the export awaiting access) and the workspace were verified in
 * a real browser on an isolated stack at 1440, 768 and 390 px on 2026-12-03; it does not wait for full data coverage.
 */
import type { RouteObject } from 'react-router'
import { FiscalRoute } from './pages'

export const ready = true

export const fiscalRoutes: RouteObject[] = [{ path: 'cheklar', element: <FiscalRoute /> }]
