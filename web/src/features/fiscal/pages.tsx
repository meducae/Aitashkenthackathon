/** Lazily loaded page of Fiskal cheklar, inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const FiscalPage = lazy(() => import('./FiscalPage'))

export function FiscalRoute() {
  return (
    <LazyPage>
      <FiscalPage />
    </LazyPage>
  )
}
