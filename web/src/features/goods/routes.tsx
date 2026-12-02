/**
 * Routes of the goods area. Ready: 2026-12-02, verified on the merged API (snapshot snp_20261202T153817_b0302f, the
 * open-window rebuild) in Chrome at 1440, 768 and 390: the registry list and the Shakar entry with its three observed
 * series (uzex.uz weekly exchange quotes; narx.stat.uz regional and district retail, weekly; SIAT Tashkent markets,
 * monthly), each with its chart, unit statement and limitations; no console errors, no overflow.
 */
import type { RouteObject } from 'react-router'
import { EntryRoute, GoodsRoute } from './pages'

export const ready = true

export const goodsRoutes: RouteObject[] = [
  { path: 'tovarlar', element: <GoodsRoute /> },
  { path: 'tovarlar/:productId', element: <EntryRoute /> },
]
