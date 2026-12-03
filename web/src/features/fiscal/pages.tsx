/** Lazily loaded pages of this area (Fiskal cheklar, Chakana narxlar), each inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const FiscalPage = lazy(() => import('./FiscalPage'))
const RetailPage = lazy(() => import('./retail/RetailPage'))

export function FiscalRoute() {
  return (
    <LazyPage>
      <FiscalPage />
    </LazyPage>
  )
}

export function RetailRoute() {
  return (
    <LazyPage>
      <RetailPage />
    </LazyPage>
  )
}
