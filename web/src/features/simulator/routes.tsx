/**
 * Routes of the market simulator area. Ready: verified in a real-stack browser check (platform/v1 75e99fd, calibrated
 * sugar-market showcase run on snapshot data, 1440/768/390 px and reduced motion).
 */
import type { RouteObject } from 'react-router'
import { PriceScenarioRoute, SimulatorRoute } from './pages'

export const ready = true

/**
 * /simulyator/bir-oylik (directive 06 frame 5) is routed and linked in every build since the user's order of 2026-12-03
 * (everything working locally must work on the server). Its endpoint was checked on the live dev data by xray-simulation
 * (the per-seller daily dataset, a chosen entity: eligible, with the entity's observed days); where a snapshot has no
 * dataset with per-seller daily prices the page shows its labelled empty state (checked on simweb's stack).
 */
export const PRICE_SCENARIO_READY = true

export const simulatorRoutes: RouteObject[] = [
  { path: 'simulyator', element: <SimulatorRoute /> },
  ...(PRICE_SCENARIO_READY || import.meta.env.DEV ? [{ path: 'simulyator/bir-oylik', element: <PriceScenarioRoute /> }] : []),
  { path: 'simulyator/:runId', element: <SimulatorRoute /> },
]
