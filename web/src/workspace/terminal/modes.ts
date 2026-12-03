/**
 * The seven workspace modes of directive 11 (decision 61): connected views over one terminal state, switched from the
 * terminal toolbar (no rail entries of their own). A mode is offered once its route is registered in the area registry
 * (ready in production, listed in development) and the user holds its permission, so the switch never links to a page
 * that does not exist.
 *
 * The area registry imports every routes module, so TerminalLayout (which reads it through this file) belongs in lazily
 * loaded pages only, as every page already is; a routes module that imported it eagerly would form an import cycle.
 */
import type { IconName } from '../../design-system/icons/registry'
import { AREA_READY } from '../../features/registry'

export type TerminalModeId = 'overview' | 'spatial' | 'charts' | 'heatmap' | 'investigation' | 'replay' | 'simulation'

export interface TerminalMode {
  id: TerminalModeId
  label: string
  path: string
  icon: IconName
  permission: string
}

export const TERMINAL_MODES: readonly TerminalMode[] = [
  { id: 'overview', label: 'Bozor sharhi', path: '/monitoring', icon: 'gauge', permission: 'market.read' },
  { id: 'spatial', label: 'Hududlar', path: '/hududlar', icon: 'globe', permission: 'market.read' },
  { id: 'charts', label: 'Grafiklar', path: '/grafik', icon: 'chart', permission: 'market.read' },
  { id: 'heatmap', label: 'Issiqlik xaritasi', path: '/issiqlik', icon: 'grid', permission: 'market.read' },
  { id: 'investigation', label: 'Tekshiruv', path: '/tekshiruvlar', icon: 'courthouse', permission: 'cases.read' },
  // GET /surveillance/replay needs signals.read.
  { id: 'replay', label: 'Qayta ko‘rish', path: '/qayta-korish', icon: 'history', permission: 'signals.read' },
  { id: 'simulation', label: 'Simulyatsiya', path: '/simulyator', icon: 'flask', permission: 'market.read' },
]

/** Whether a mode's route exists here: ready in production, registered in development. */
export function isModeAvailable(mode: TerminalMode, ready: Record<string, boolean> = AREA_READY, dev = import.meta.env.DEV): boolean {
  if (!(mode.path in ready)) return false
  return ready[mode.path] === true || dev
}

export function modeFor(pathname: string): TerminalMode | undefined {
  return TERMINAL_MODES.find((m) => pathname === m.path || pathname.startsWith(`${m.path}/`))
}
