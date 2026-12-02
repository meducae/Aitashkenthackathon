/**
 * Routes of the goods area. Not ready yet: re-verify after the live refresh (directive 05 item 7). 2026-12-02:
 * verified on the merged API (snapshot snp_20261202T101516_0ac590) in Chrome at 1440, 768 and 390: registries, an
 * entry with its wholesale and retail series, limitations and units; no console errors, no overflow.
 */
import type { RouteObject } from 'react-router'
import { EntryRoute, GoodsRoute } from './pages'

export const ready = false

export const goodsRoutes: RouteObject[] = [
  { path: 'tovarlar', element: <GoodsRoute /> },
  { path: 'tovarlar/:productId', element: <EntryRoute /> },
]
