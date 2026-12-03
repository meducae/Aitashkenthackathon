/**
 * The /monitoring regional market map, loaded on mount only (its code and MapLibre stay out of the page's chunk).
 * Render it inside Suspense: `<Suspense fallback={…}><LazyMonitoringMapPanel /></Suspense>`. No props.
 */
import { lazy } from 'react'

export const LazyMonitoringMapPanel = lazy(() => import('./MonitoringMapPanel'))
