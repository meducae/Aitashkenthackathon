/** Lazily loaded page of Ma’lumot va metodologiya, inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const SourcesPage = lazy(() => import('./SourcesPage'))

export function SourcesRoute() {
  return (
    <LazyPage>
      <SourcesPage />
    </LazyPage>
  )
}
