/** Lazily loaded pages of Korxonalar va Market DNA, each inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const EnterprisesPage = lazy(() => import('./EnterprisesPage'))
const EntityPage = lazy(() => import('./EntityPage'))

export function EnterprisesRoute() {
  return (
    <LazyPage>
      <EnterprisesPage />
    </LazyPage>
  )
}

export function EntityRoute() {
  return (
    <LazyPage>
      <EntityPage />
    </LazyPage>
  )
}

const ExplanationRequestPage = lazy(() => import('./ExplanationRequestPage'))
const ExplanationPage = lazy(() => import('./ExplanationPage'))

export function ExplanationRequestRoute() {
  return (
    <LazyPage>
      <ExplanationRequestPage />
    </LazyPage>
  )
}

export function ExplanationRoute() {
  return (
    <LazyPage>
      <ExplanationPage />
    </LazyPage>
  )
}
