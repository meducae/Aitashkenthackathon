/**
 * Routes of the market simulator area. Ready: verified in a real-stack browser check (platform/v1 75e99fd, calibrated
 * sugar-market showcase run on snapshot data, 1440/768/390 px and reduced motion).
 */
import type { RouteObject } from 'react-router'
import { SimulatorRoute } from './pages'

export const ready = true

export const simulatorRoutes: RouteObject[] = [
  { path: 'simulyator', element: <SimulatorRoute /> },
  { path: 'simulyator/:runId', element: <SimulatorRoute /> },
]
