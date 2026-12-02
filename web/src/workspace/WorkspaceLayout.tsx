/**
 * The operational workspace shell: compact density, light flat surfaces (UZEX-final principles), a navigation rail,
 * a top bar with the data-provenance context and the account menu. Pages render their own header inside <main>.
 */
import { AnimatePresence, LayoutGroup, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { useAuth } from '../app/auth'
import { PRODUCT_NAME } from '../content'
import { cx } from '../design-system/cx'
import { Icon } from '../design-system/icons/Icon'
import { EASE_STANDARD, motionS } from '../design-system/motion'
import { Swap, WorkspaceMotion } from '../design-system/motionPrimitives'
import { NAV, isCurrent, isListed, isReady } from './nav'
import styles from './WorkspaceLayout.module.css'

function useWorkspaceSurface() {
  useEffect(() => {
    const html = document.documentElement
    const previous = html.dataset.surface
    html.dataset.surface = 'workspace'
    return () => {
      if (previous) html.dataset.surface = previous
      else delete html.dataset.surface
    }
  }, [])
}

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const { can } = useAuth()
  const { pathname } = useLocation()
  return (
    // One layout group per copy of the navigation (rail, drawer): the current marker moves within its own copy.
    <LayoutGroup id={onNavigate ? 'nav-drawer' : 'nav-rail'}>
    <nav aria-label="Ish maydoni bo‘limlari" className={styles.nav}>
      {NAV.map((group) => {
        const items = group.items.filter((item) => can(item.permission) && isListed(item))
        if (!items.length) return null
        return (
          <div key={group.label} className={styles.navGroup}>
            <p className={styles.navGroupLabel}>{group.label}</p>
            <ul>
              {items.map((item) => {
                const current = isCurrent(item, pathname)
                return (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      className={cx(styles.navItem, current && styles.navItemCurrent)}
                      aria-current={current ? 'page' : undefined}
                      onClick={onNavigate}
                    >
                      {current && (
                        // Shared layout: the current-section marker slides from the previous section to this one.
                        <motion.span
                          layoutId="nav-current"
                          className={styles.navMarker}
                          transition={{ duration: motionS('layout'), ease: EASE_STANDARD }}
                          aria-hidden="true"
                        />
                      )}
                      <Icon name={item.icon} size={20} filled={current} />
                      <span>{item.label}</span>
                      {!isReady(item) && <span className={styles.navPending}>qurilmoqda</span>}
                    </NavLink>
                  </li>
                )
              })}
            </ul>
          </div>
        )
      })}
    </nav>
    </LayoutGroup>
  )
}

function AccountMenu() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  if (!user) return null
  return (
    <div className={styles.account}>
      <button
        type="button"
        className={styles.accountButton}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}
      >
        <Icon name="user" size={20} />
        <span className={styles.accountName}>{user.display_name}</span>
        <Icon name="chevron-down" size={16} />
      </button>
      {open && (
        <div className={styles.accountMenu} role="menu" onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}>
          <p className={styles.accountMeta}>
            {user.username} · {user.roles.join(', ')}
          </p>
          <button
            type="button"
            role="menuitem"
            className={styles.menuItem}
            onClick={async () => {
              setOpen(false)
              await signOut()
              navigate('/kirish', { replace: true })
            }}
          >
            <Icon name="sign-out" size={16} /> Chiqish
          </button>
        </div>
      )}
    </div>
  )
}

export function WorkspaceLayout() {
  useWorkspaceSurface()
  const [drawer, setDrawer] = useState(false)
  const { pathname } = useLocation()

  return (
    // Motion follows the app's reduced-motion setting as well as the OS one.
    <WorkspaceMotion>
    <div className={styles.shell} data-density="compact">
      <a className={styles.skip} href="#ws-main">
        Asosiy mazmunga o‘tish
      </a>
      <aside className={styles.rail}>
        <NavLink to="/" className={styles.brand} aria-label={`${PRODUCT_NAME}, ochiq sahifa`}>
          <span className={styles.brandName}>{PRODUCT_NAME}</span>
          <span className={styles.brandCode}>AI-11</span>
        </NavLink>
        <Navigation />
      </aside>
      <div className={styles.column}>
        <header className={styles.topbar}>
          <button type="button" className={styles.menuButton} aria-label="Bo‘limlar" aria-expanded={drawer} onClick={() => setDrawer(true)}>
            <Icon name="menu" size={20} />
          </button>
          <span className={styles.topbarBrand}>{PRODUCT_NAME}</span>
          <div className={styles.topbarSpacer} />
          <AccountMenu />
        </header>
        <main id="ws-main" className={styles.main} tabIndex={-1}>
          {/* Another page (a section, or a drill-down such as matrix -> episode) fades in; filters and other search
              parameters keep the same page and never replay it. */}
          <Swap swapKey={pathname} className={styles.page}>
            <Outlet />
          </Swap>
        </main>
        <footer className={styles.footer}>
          Mustaqil tahliliy vosita. Davlat organlari tomonidan tasdiqlanmagan va ularning rasmiy xizmati emas. Statistik
          signallar huquqiy xulosa emas: qarorni vakolatli tahlilchi qabul qiladi.
        </footer>
      </div>
      <AnimatePresence>
        {drawer && (
          <motion.div className={styles.drawerScrim} onClick={() => setDrawer(false)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: motionS('panel') }}>
            <motion.div
              className={styles.drawer}
              role="dialog"
              aria-modal="true"
              aria-label="Bo‘limlar"
              onClick={(e) => e.stopPropagation()}
              onKeyDown={(e) => e.key === 'Escape' && setDrawer(false)}
              initial={{ x: -24, opacity: 0 }}
              animate={{ x: 0, opacity: 1 }}
              exit={{ x: -24, opacity: 0 }}
              transition={{ duration: motionS('panel'), ease: EASE_STANDARD }}
            >
              <div className={styles.drawerHead}>
                <span className={styles.brandName}>{PRODUCT_NAME}</span>
                <button type="button" className={styles.menuButton} aria-label="Yopish" onClick={() => setDrawer(false)} autoFocus>
                  <Icon name="close" size={20} />
                </button>
              </div>
              <Navigation onNavigate={() => setDrawer(false)} />
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
    </WorkspaceMotion>
  )
}
