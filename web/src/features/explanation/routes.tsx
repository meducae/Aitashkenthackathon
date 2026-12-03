/**
 * Routes of Narx izohi (session dna). Not ready yet: verify in a browser on the real snapshot at 1440, 768 and 390
 * before listing the area in production navigation.
 */
import type { RouteObject } from 'react-router'
import { ExplanationRequestRoute, ExplanationRoute } from '../dna/pages'

export const ready = false

export const explanationRoutes: RouteObject[] = [
  { path: 'narx-izohi', element: <ExplanationRequestRoute /> },
  { path: 'narx-izohi/:explanationId', element: <ExplanationRoute /> },
]
