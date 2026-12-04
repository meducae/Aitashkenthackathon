/**
 * The dashboard's 3D map of Uzbekistan (MonitoringMap.tsx, the hero map), loaded on mount only: its code and MapLibre
 * stay out of the page's chunk. Render it inside Suspense: `<Suspense fallback={…}><LazyMonitoringMap3D /></Suspense>`.
 * MonitoringPage mounts the hero through this wrapper; the earlier Map3D.tsx, its canvas and the 2D panel are gone.
 */
import { lazy } from 'react'

export const LazyMonitoringMap3D = lazy(() => import('./MonitoringMap'))
