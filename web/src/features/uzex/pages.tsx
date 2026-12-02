/** Lazily loaded pages of the UZEX area, each inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const UzexPage = lazy(() => import('./UzexPage'))
const SeriesPage = lazy(() => import('./SeriesPage'))

export function UzexRoute() {
  return (
    <LazyPage>
      <UzexPage />
    </LazyPage>
  )
}

export function SeriesRoute() {
  return (
    <LazyPage>
      <SeriesPage />
    </LazyPage>
  )
}
