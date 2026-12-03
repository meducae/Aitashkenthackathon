/** Lazily loaded pages of the hypotheses workspace and the replay, inside their Suspense boundary (keeps ECharts out of the index chunk). */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const HypothesesPage = lazy(() => import('./HypothesesPage'))
const ReplayPage = lazy(() => import('./ReplayPage'))

export function HypothesesRoute() {
  return (
    <LazyPage>
      <HypothesesPage />
    </LazyPage>
  )
}

export function ReplayRoute() {
  return (
    <LazyPage>
      <ReplayPage />
    </LazyPage>
  )
}
