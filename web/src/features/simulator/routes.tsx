/**
 * Routes of the market simulator area. `ready` stays false until the screen is verified on a real calibrated run in a
 * browser; production navigation lists an area only when it is ready.
 */
import type { RouteObject } from 'react-router'
import { SimulatorRoute } from './pages'

export const ready = false

export const simulatorRoutes: RouteObject[] = [
  { path: 'simulyator', element: <SimulatorRoute /> },
  { path: 'simulyator/:runId', element: <SimulatorRoute /> },
]
