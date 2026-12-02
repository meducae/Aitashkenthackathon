/** Lazily loaded administration page, inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const AdminPage = lazy(() => import('./AdminPage'))

export function AdminRoute() {
  return (
    <LazyPage>
      <AdminPage />
    </LazyPage>
  )
}
