/**
 * Routes of Fiskal cheklar. Every section reads the real /api/v1/fiscal endpoints. `ready` stays false until the
 * browser check with real receipts that users entered by hand (1440, 768 and 390 px) has passed.
 */
import type { RouteObject } from 'react-router'
import { FiscalRoute } from './pages'

export const ready = false

export const fiscalRoutes: RouteObject[] = [{ path: 'cheklar', element: <FiscalRoute /> }]
