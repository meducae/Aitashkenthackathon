/**
 * Routes of Boshqaruv (administration). Ready: verified in a real-stack browser check (platform/v1 75e99fd, real
 * /admin/* and /ops/jobs API on a throwaway database, 1440/768/390 px and reduced motion; a role change confirmed and
 * reverted, the audit chain check run).
 */
import type { RouteObject } from 'react-router'
import { AdminRoute } from './pages'

export const ready = true

export const adminRoutes: RouteObject[] = [{ path: 'boshqaruv', element: <AdminRoute /> }]
