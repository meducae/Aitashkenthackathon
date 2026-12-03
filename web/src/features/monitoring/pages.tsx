/** Lazily loaded page of the Monitoring Center, inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const MonitoringPage = lazy(() => import('./MonitoringPage'))

export function MonitoringRoute() {
  return (
    <LazyPage>
      <MonitoringPage />
    </LazyPage>
  )
}
