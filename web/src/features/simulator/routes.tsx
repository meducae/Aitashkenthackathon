/**
 * Routes of the market simulator area. Ready: verified in a real-stack browser check (platform/v1 75e99fd, calibrated
 * sugar-market showcase run on snapshot data, 1440/768/390 px and reduced motion).
 */
import type { RouteObject } from 'react-router'
import { PriceScenarioRoute, SimulatorRoute } from './pages'

export const ready = true

/**
 * /simulyator/bir-oylik (directive 06 frame 5) is development-only in the final (docs/PRODUCT.md, 2026-12-03 22:35): it is
 * routed and linked only in development builds, and no core screen links to it. Elsewhere its path opens the lab
 * without a run (SimulatorPage). The page itself works (checked live in round 1); it is recorded as a next stage.
 */
export const PRICE_SCENARIO_READY = false

export const simulatorRoutes: RouteObject[] = [
  { path: 'simulyator', element: <SimulatorRoute /> },
  ...(PRICE_SCENARIO_READY || import.meta.env.DEV ? [{ path: 'simulyator/bir-oylik', element: <PriceScenarioRoute /> }] : []),
  { path: 'simulyator/:runId', element: <SimulatorRoute /> },
]
