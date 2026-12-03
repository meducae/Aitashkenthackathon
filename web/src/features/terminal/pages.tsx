/** Lazily loaded terminal pages, inside their Suspense boundary (TerminalLayout is imported only from lazy pages). */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const ChartsTerminalPage = lazy(() => import('./ChartsTerminalPage'))

export function ChartsTerminalRoute() {
  return (
    <LazyPage>
      <ChartsTerminalPage />
    </LazyPage>
  )
}
