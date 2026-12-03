/** Lazily loaded page of the simulator area, inside its Suspense boundary (keeps ECharts and the lab out of the index chunk). */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const SimulatorPage = lazy(() => import('./SimulatorPage'))
const PriceScenarioPage = lazy(() => import('./PriceScenarioPage'))

export function SimulatorRoute() {
  return (
    <LazyPage>
      <SimulatorPage />
    </LazyPage>
  )
}

export function PriceScenarioRoute() {
  return (
    <LazyPage>
      <PriceScenarioPage />
    </LazyPage>
  )
}
