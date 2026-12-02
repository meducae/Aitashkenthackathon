/**
 * Workspace navigation (lead-owned). Each entry names the permission the server enforces for its data; entries the
 * user cannot use are hidden, but hiding is only a convenience: every API call is checked on the server.
 */
import type { IconName } from '../design-system/icons/registry'

export interface NavItem {
  to: string
  label: string
  icon: IconName
  permission: string
  /** Paths that also mark this entry as current (detail pages). */
  match?: string[]
}

export interface NavGroup {
  label: string
  items: NavItem[]
}

export const NAV: NavGroup[] = [
  {
    label: 'Bozor',
    items: [
      { to: '/bozor', label: 'Bozor sharhi', icon: 'chart-bars', permission: 'market.read' },
      { to: '/tahlil', label: 'Bozor tahlili', icon: 'chart2', permission: 'market.read', match: ['/mahsulot', '/sotuvchi'] },
    ],
  },
  {
    label: 'Raqobat',
    items: [
      { to: '/signallar', label: 'Signallar navbati', icon: 'pulse', permission: 'signals.read' },
      { to: '/tekshiruvlar', label: 'Tekshiruvlar', icon: 'courthouse', permission: 'cases.read' },
      { to: '/ai-analyst', label: 'AI tahlilchi', icon: 'agent', permission: 'ai.use' },
    ],
  },
  {
    label: 'Ma’lumot',
    items: [
      { to: '/cheklar', label: 'Fiskal cheklar', icon: 'receipt', permission: 'fiscal.read' },
      { to: '/manbalar', label: 'Manbalar va sifat', icon: 'layer', permission: 'sources.read' },
    ],
  },
  {
    label: 'Tizim',
    items: [{ to: '/boshqaruv', label: 'Boshqaruv', icon: 'settings', permission: 'admin.users' }],
  },
]

export function isCurrent(item: NavItem, pathname: string): boolean {
  if (pathname === item.to || pathname.startsWith(`${item.to}/`)) return true
  return (item.match ?? []).some((p) => pathname === p || pathname.startsWith(`${p}/`))
}

/** First workspace route the user may open (after login or from "/ish"). */
export function homeFor(can: (permission: string) => boolean): string {
  for (const group of NAV) for (const item of group.items) if (can(item.permission)) return item.to
  return '/boshqaruv'
}
