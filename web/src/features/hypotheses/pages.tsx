/** Lazily loaded page of the hypotheses workspace, inside its Suspense boundary (keeps ECharts and the workspace out of the index chunk). */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const HypothesesPage = lazy(() => import('./HypothesesPage'))

export function HypothesesRoute() {
  return (
    <LazyPage>
      <HypothesesPage />
    </LazyPage>
  )
}
