/** Lazily loaded page of the local markets area, inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const LocalMarketsPage = lazy(() => import('./LocalMarketsPage'))

export function LocalMarketsRoute() {
  return (
    <LazyPage>
      <LocalMarketsPage />
    </LazyPage>
  )
}
