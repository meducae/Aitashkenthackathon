/** Lazily loaded pages of Korxonalar va Market DNA, each inside its Suspense boundary. */
import { lazy, Suspense } from 'react'
import { Skeleton } from '../../design-system/components/Skeleton'  // not the barrel: this module is eager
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

const MarketDnaPanelImpl = lazy(() => import('./MarketDnaPanel'))

/** The terminal's Market DNA panel (directive 11 §13): lazy, so ECharts loads only with it. */
export function MarketDnaPanel() {
  return (
    <Suspense fallback={<Skeleton shape="block" height="12rem" />}>
      <MarketDnaPanelImpl />
    </Suspense>
  )
}
