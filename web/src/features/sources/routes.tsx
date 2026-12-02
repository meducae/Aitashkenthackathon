/**
 * Routes of Ma’lumot va metodologiya. Every tab reads the real API over the current snapshot (verified against a
 * snapshot built from the stored reference files and the organizer registry).
 */
import type { RouteObject } from 'react-router'
import { SourcesRoute } from './pages'

export const ready = true

export const sourcesRoutes: RouteObject[] = [{ path: 'manbalar', element: <SourcesRoute /> }]
