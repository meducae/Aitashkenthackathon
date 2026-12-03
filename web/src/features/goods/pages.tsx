/** Lazily loaded pages of the essential goods area, each inside its Suspense boundary. */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const GoodsPage = lazy(() => import('./GoodsPage'))
const EntryPage = lazy(() => import('./EntryPage'))

export function GoodsRoute() {
  return (
    <LazyPage>
      <GoodsPage />
    </LazyPage>
  )
}

export function EntryRoute() {
  return (
    <LazyPage>
      <EntryPage />
    </LazyPage>
  )
}
