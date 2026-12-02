/** Lazily loaded page of the AI analyst, inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const AnalystPage = lazy(() => import('./AnalystPage'))

export function AnalystRoute() {
  return (
    <LazyPage>
      <AnalystPage />
    </LazyPage>
  )
}
