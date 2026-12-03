/**
 * Routes of the monitoring area. Ready (the lead's approval, 2026-12-03, round 13): listed in production and the first
 * area of every role with market.read. 2026-12-02: verified on the merged API (snapshot snp_20261202T101516_0ac590) in
 * Chrome at 1440, 768 and 390: events, ongoing episodes with their as-of date, economic indicators and freshness; no
 * console errors, no overflow. 2026-12-03: the live demo (round 11) at 1440 and 390 with the market ticker over live
 * data; its page-width bug fixed in round 12 (the ticker's track contains its hidden labels), re-measured without
 * overflow at 1440 and 390 together with the command view's focus row.
 */
import type { RouteObject } from 'react-router'
import { MonitoringRoute } from './pages'

export const ready = true

export const monitoringRoutes: RouteObject[] = [{ path: 'monitoring', element: <MonitoringRoute /> }]
