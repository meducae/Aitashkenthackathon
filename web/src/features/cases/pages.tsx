/** Lazily loaded pages of the investigation workspace, inside their Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const CasesPage = lazy(() => import('./CasesPage'))
const CasePage = lazy(() => import('./CasePage'))

export function CasesRoute() {
  return (
    <LazyPage>
      <CasesPage />
    </LazyPage>
  )
}

export function CaseRoute() {
  return (
    <LazyPage>
      <CasePage />
    </LazyPage>
  )
}
