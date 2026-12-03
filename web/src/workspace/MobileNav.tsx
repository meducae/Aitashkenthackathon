/**
 * Phones get their own navigation (directive 15 §9): a floating bottom bar of the four primary destinations and a
 * «Ko‘proq» sheet with the rest of the workspace's sections. Both read the sidebar's entries (NAV), with the same
 * permissions and readiness, so nothing is reachable here that is hidden there and nothing is lost. The sheet is a
 * React Aria modal: it keeps focus inside, locks the page's scroll, closes on Escape or a press outside, and returns
 * focus to «Ko‘proq».
 */
import { useState } from 'react'
import { Dialog, Modal, ModalOverlay } from 'react-aria-components'
import { NavLink, useLocation } from 'react-router'
import { useAuth } from '../app/auth'
import { Icon } from '../design-system/icons/Icon'
import type { IconName } from '../design-system/icons/registry'
import { NAV, canSee, isCurrent, isListed, type NavItem } from './nav'
import styles from './WorkspaceLayout.module.css'

/** The bar's destinations (directive 15 §9.2), each an existing route; «Ko‘proq» holds every other section. */
const PRIMARY: readonly { to: string; label: string; icon: IconName }[] = [
  { to: '/monitoring', label: 'Monitoring', icon: 'gauge' },
  { to: '/grafik', label: 'Narxlar', icon: 'chart' },
  { to: '/tekshiruvlar', label: 'Tekshiruv', icon: 'courthouse' },
  { to: '/ai-analyst', label: 'AI', icon: 'agent' },
]

const currentOf = (item: NavItem, pathname: string) =>
  isCurrent(item, pathname) ? (pathname === item.to ? ('page' as const) : ('true' as const)) : undefined

export function MobileNav() {
  const { can } = useAuth()
  const { pathname } = useLocation()
  const [more, setMore] = useState(false)
  const visible = new Map(
    NAV.flatMap((g) => g.items)
      .filter((item) => canSee(can, item) && isListed(item))
      .map((item) => [item.to, item]),
  )
  const primary = PRIMARY.filter((p) => visible.has(p.to))
  const rest = NAV.map((g) => ({
    label: g.label,
    items: g.items.filter((item) => visible.has(item.to) && !PRIMARY.some((p) => p.to === item.to)),
  })).filter((g) => g.items.length > 0)
  const inRest = rest.some((g) => g.items.some((item) => isCurrent(item, pathname)))

  return (
    <>
      <nav aria-label="Asosiy bo‘limlar" className={styles.bottomBar}>
        <ul>
          {primary.map((p) => {
            const current = currentOf(visible.get(p.to)!, pathname)
            return (
              <li key={p.to}>
                <NavLink to={p.to} className={styles.bottomItem} aria-current={current} data-current={current ? true : undefined}>
                  <Icon name={p.icon} size={24} filled={Boolean(current)} />
                  <span>{p.label}</span>
                </NavLink>
              </li>
            )
          })}
          {rest.length > 0 && (
            <li>
              <button
                type="button"
                className={styles.bottomItem}
                aria-haspopup="dialog"
                aria-expanded={more}
                data-current={inRest || undefined}
                onClick={() => setMore(true)}
              >
                <Icon name="more" size={24} />
                <span>Ko‘proq</span>
              </button>
            </li>
          )}
        </ul>
      </nav>
      <ModalOverlay isOpen={more} onOpenChange={setMore} isDismissable className={styles.sheetScrim}>
        <Modal className={styles.sheet}>
          <Dialog aria-label="Ko‘proq bo‘limlar" className={styles.sheetDialog}>
            <div className={styles.sheetHead}>
              <span className={styles.sheetTitle}>Ko‘proq</span>
              <button type="button" className={styles.menuButton} aria-label="Yopish" onClick={() => setMore(false)} autoFocus>
                <Icon name="close" size={20} />
              </button>
            </div>
            {rest.map((g, index) => (
              <section key={g.label} aria-labelledby={`ws-more-${index}`} className={styles.sheetGroup}>
                <h2 id={`ws-more-${index}`} className={styles.sheetGroupLabel}>
                  {g.label}
                </h2>
                <ul>
                  {g.items.map((item) => {
                    const current = currentOf(item, pathname)
                    return (
                      <li key={item.to}>
                        <NavLink
                          to={item.to}
                          className={styles.sheetItem}
                          aria-current={current}
                          data-current={current ? true : undefined}
                          onClick={() => setMore(false)}
                        >
                          <Icon name={item.icon} size={20} filled={Boolean(current)} />
                          <span>{item.label}</span>
                        </NavLink>
                      </li>
                    )
                  })}
                </ul>
              </section>
            ))}
          </Dialog>
        </Modal>
      </ModalOverlay>
    </>
  )
}
