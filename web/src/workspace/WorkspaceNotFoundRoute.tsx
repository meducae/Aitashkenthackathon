/** The workspace's not-found page (D1), loaded lazily inside its Suspense boundary, so the router adds nothing heavy. */
import { lazy } from 'react'
import { LazyPage } from '../features/shared/PageFallback'

const WorkspaceNotFound = lazy(() => import('./WorkspaceNotFound'))

export function WorkspaceNotFoundRoute() {
  return (
    <LazyPage>
      <WorkspaceNotFound />
    </LazyPage>
  )
}
