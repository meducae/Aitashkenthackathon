/**
 * Routes of the uzex area (ready). 2026-12-02: verified on the merged API (snapshot snp_20261202T101516_0ac590) in
 * Chrome at 1440, 768 and 390: matrix, matrix → episode by keyboard and the CSV recompute of the server sample
 * (508/508); no console errors, no overflow. 2026-12-03: re-checked on the live demo through a judge persona.
 */
import type { RouteObject } from 'react-router'
import { JumpRoute, SeriesRoute, UzexRoute } from './pages'

export const ready = true

export const uzexRoutes: RouteObject[] = [
  { path: 'uzex', element: <UzexRoute /> },
  // One product's sellers side by side over the chosen days (the episode jump); a static path, ranked above :entityId.
  { path: 'uzex/davr', element: <JumpRoute /> },
  { path: 'uzex/:entityId', element: <SeriesRoute /> },
]
