/** The lazily loaded heatmap page, inside its Suspense boundary (TerminalLayout is imported only from lazy pages). */
import { lazy } from 'react'
import { LazyPage } from '../shared/PageFallback'

const HeatmapTerminalPage = lazy(() => import('./HeatmapTerminalPage'))

export function HeatmapTerminalRoute() {
  return (
    <LazyPage>
      <HeatmapTerminalPage />
    </LazyPage>
  )
}
