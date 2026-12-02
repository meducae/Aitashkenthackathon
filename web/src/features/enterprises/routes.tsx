/**
 * Routes of Korxonalar va Market DNA (session dna). Not ready yet: verify in a browser on the real snapshot at 1440,
 * 768 and 390 before listing the area in production navigation.
 */
import type { RouteObject } from 'react-router'
import { EnterprisesRoute, EntityRoute } from '../dna/pages'

export const ready = false

export const enterprisesRoutes: RouteObject[] = [
  { path: 'korxonalar', element: <EnterprisesRoute /> },
  { path: 'korxonalar/:entityId', element: <EntityRoute /> },
]
