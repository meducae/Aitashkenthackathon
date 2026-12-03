/**
 * The dashboard's 3D map of Uzbekistan (Map3D.tsx), loaded on mount only: its code and MapLibre stay out of the page's
 * chunk. Render it inside Suspense: `<Suspense fallback={…}><LazyMonitoringMap3D /></Suspense>`. No props.
 */
import { lazy } from 'react'

export const LazyMonitoringMap3D = lazy(() => import('./Map3D'))
