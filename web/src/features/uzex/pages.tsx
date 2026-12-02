/** Lazily loaded pages of the UZEX area, each inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const UzexPage = lazy(() => import('./UzexPage'))
const SeriesPage = lazy(() => import('./SeriesPage'))
const JumpPage = lazy(() => import('./JumpPage'))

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

export function JumpRoute() {
  return (
    <LazyPage>
      <JumpPage />
    </LazyPage>
  )
}
