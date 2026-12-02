/**
 * Routes of the Monitoring Center. `ready` stays false until the surveillance, observations and regulatory APIs are
 * merged and the screen is verified against real data.
 */
import type { RouteObject } from 'react-router'
import { MonitoringRoute } from './pages'

export const ready = false

export const monitoringRoutes: RouteObject[] = [{ path: 'monitoring', element: <MonitoringRoute /> }]
