/**
 * Workspace navigation (lead-owned), the information architecture of directive 15 §8: the analyst's workflow (Kuzatish,
 * Iqtisodiy tahlil, Tekshiruv, Modellashtirish), then the market data and the system. One level: group headings in one
 * sidebar. Issiqlik xaritasi and Qayta ko‘rish are terminal modes, not entries; no destination is listed twice. Each
 * entry names the permission the server enforces for its data; hiding entries is only a convenience.
 */
import type { IconName } from '../design-system/icons/registry'
import { AREA_READY } from '../features/registry'

export interface NavItem {
  to: string
  label: string
  icon: IconName
  permission: string | readonly string[] // any of these grants the entry
  /** Paths that also mark this entry as current. */
  match?: string[]
}

export interface NavGroup {
  label: string
  items: NavItem[]
}

export const NAV: NavGroup[] = [
  {
    label: 'Kuzatish',
    items: [
      { to: '/monitoring', label: 'Monitoring markazi', icon: 'gauge', permission: 'market.read' },
      { to: '/uzex', label: 'UZEX kuzatuvi', icon: 'trade', permission: 'market.read' },
      { to: '/grafik', label: 'Narx terminali', icon: 'chart', permission: 'market.read' },
    ],
  },
  {
    label: 'Iqtisodiy tahlil',
    items: [
      { to: '/korxonalar', label: 'Korxonalar va Market DNA', icon: 'building', permission: 'market.read' },
      { to: '/narx-izohi', label: 'Narx izohi', icon: 'graph', permission: 'market.read' },
    ],
  },
  {
    label: 'Tekshiruv',
    // The hypotheses of a case (/tekshiruvlar/:caseId/gipotezalar) are inside Tekshiruvlar.
    items: [
      { to: '/tekshiruvlar', label: 'Tekshiruvlar', icon: 'courthouse', permission: 'cases.read' },
      { to: '/ai-analyst', label: 'AI tahlilchi', icon: 'agent', permission: 'ai.use' },
    ],
  },
  {
    label: 'Modellashtirish',
    items: [{ to: '/simulyator', label: 'Bozor simulyatori', icon: 'flask', permission: 'market.read' }],
  },
  {
    label: 'Bozor ma’lumotlari',
    // Fiskal cheklar and Chakana narxlar stay listed (the user, 2026-12-04 00:25: «yashirin qolmasin»).
    items: [
      { to: '/tovarlar', label: 'Muhim tovarlar', icon: 'box2', permission: 'market.read' },
      { to: '/hududlar', label: 'Mahalliy bozorlar', icon: 'map-pin', permission: 'market.read' },
      { to: '/cheklar', label: 'Fiskal cheklar', icon: 'receipt', permission: 'fiscal.read' },
      { to: '/chakana', label: 'Chakana narxlar', icon: 'store', permission: 'market.read' },
    ],
  },
  {
    label: 'Tizim',
    items: [
      { to: '/manbalar', label: 'Ma’lumot va metodologiya', icon: 'layer', permission: 'sources.read' },
      {
        to: '/boshqaruv',
        label: 'Boshqaruv',
        icon: 'settings',
        permission: ['admin.users', 'admin.audit', 'admin.system'],
      },
    ],
  },
]

/** Production lists only ready areas; development also lists the rest, marked as under construction. */
/** Whether the user may see an entry: one permission, or any of several. */
export function canSee(can: (permission: string) => boolean, item: NavItem): boolean {
  return typeof item.permission === 'string' ? can(item.permission) : item.permission.some(can)
}

export function isListed(item: NavItem): boolean {
  return AREA_READY[item.to] === true || import.meta.env.DEV
}

export function isReady(item: NavItem): boolean {
  return AREA_READY[item.to] === true
}

export function isCurrent(item: NavItem, pathname: string): boolean {
  if (pathname === item.to || pathname.startsWith(`${item.to}/`)) return true
  return (item.match ?? []).some((p) => pathname === p || pathname.startsWith(`${p}/`))
}

/** First workspace area the user may open (after login or from /ish). */
export function homeFor(can: (permission: string) => boolean): string {
  for (const group of NAV) {
    for (const item of group.items) if (canSee(can, item) && isReady(item)) return item.to
  }
  for (const group of NAV) for (const item of group.items) if (canSee(can, item) && isListed(item)) return item.to
  return '/kirish'
}
