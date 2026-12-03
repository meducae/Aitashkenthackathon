/**
 * The heatmap mode of the terminal (directive 11 §12, decision 61; the user's order of 2026-12-03 13:55): /issiqlik.
 */
import type { RouteObject } from 'react-router'
import { HeatmapTerminalRoute } from './pages'

export const ready = true

export const heatmapRoutes: RouteObject[] = [{ path: 'issiqlik', element: <HeatmapTerminalRoute /> }]
