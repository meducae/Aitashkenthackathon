/**
 * Routes of the monitoring area. Not ready yet: re-verify after the live refresh (directive 05 item 7). 2026-12-02:
 * verified on the merged API (snapshot snp_20261202T101516_0ac590) in Chrome at 1440, 768 and 390: events, ongoing
 * episodes with their as-of date, economic indicators and freshness; no console errors, no overflow.
 */
import type { RouteObject } from 'react-router'
import { MonitoringRoute } from './pages'

export const ready = false

export const monitoringRoutes: RouteObject[] = [{ path: 'monitoring', element: <MonitoringRoute /> }]
