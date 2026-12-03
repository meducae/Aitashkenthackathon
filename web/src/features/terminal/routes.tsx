/**
 * Routes of the terminal modes owned by web (directive 11 §11.SHELL). /grafik: the price terminal; browser check
 * at 1440 and 390 after round 12.
 */
import type { RouteObject } from 'react-router'
import { ChartsTerminalRoute } from './pages'

export const ready = true

export const terminalRoutes: RouteObject[] = [{ path: 'grafik', element: <ChartsTerminalRoute /> }]
