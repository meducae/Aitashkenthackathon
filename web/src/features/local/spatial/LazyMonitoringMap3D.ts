/**
 * The dashboard's 3D map of Uzbekistan (MonitoringMap.tsx, the hero map), loaded on mount only: its code and MapLibre
 * stay out of the page's chunk. Render it inside Suspense: `<Suspense fallback={…}><LazyMonitoringMap3D /></Suspense>`.
 * Web's new Monitoring layout imports MonitoringMap itself; this wrapper and Map3D.tsx go once that layout is merged.
 */
import { lazy } from 'react'

export const LazyMonitoringMap3D = lazy(() => import('./MonitoringMap'))
