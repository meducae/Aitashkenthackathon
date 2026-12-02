/**
 * Routes of the market simulator area. Ready: verified in a real-stack browser check (platform/v1 75e99fd, calibrated
 * sugar-market showcase run on snapshot data, 1440/768/390 px and reduced motion).
 */
import type { RouteObject } from 'react-router'
import { PriceScenarioRoute, SimulatorRoute } from './pages'

export const ready = true

/**
 * /simulyator/bir-oylik (directive 06 frame 5) is not verified yet: it needs a dataset with per-seller daily prices in
 * a snapshot (the six-store synthetic test, then the open uzex.uz window). Until then it is routed and linked only in
 * development builds; elsewhere the path falls through to the simulator's run route.
 */
export const PRICE_SCENARIO_READY = false

export const simulatorRoutes: RouteObject[] = [
  { path: 'simulyator', element: <SimulatorRoute /> },
  ...(PRICE_SCENARIO_READY || import.meta.env.DEV ? [{ path: 'simulyator/bir-oylik', element: <PriceScenarioRoute /> }] : []),
  { path: 'simulyator/:runId', element: <SimulatorRoute /> },
]
