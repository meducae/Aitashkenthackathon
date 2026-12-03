/**
 * The operational workspace shell: compact density, light flat surfaces (UZEX-final principles), a navigation rail,
 * a top bar with the data-provenance context and the account menu. Pages render their own header inside <main>.
 *
 * The rail is a line instrument (README decision 58, directive 10 §03): each workflow group is a spine with a short
 * tick per destination; one marker on the spine travels to the current destination; a sub-page (an episode, a run)
 * adds a branch tick. No pills or fills. It collapses to its icon axis (labels clipped, names in tooltips), and the
 * choice is kept. On the simulator the group's spine turns dashed and says «Simulyatsiya — kuzatuv emas» (decision 59).
 */
import { AnimatePresence, LayoutGroup, motion } from 'motion/react'
import { useCallback, useEffect, useState, type DOMAttributes, type ReactElement } from 'react'
import { Focusable, type FocusableElement } from 'react-aria-components'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { useAuth } from '../app/auth'
import { PRODUCT_NAME } from '../content'
import { Tooltip } from '../design-system/components'
import { Icon } from '../design-system/icons/Icon'
import { EASE_STANDARD, motionS } from '../design-system/motion'
import { Swap, WorkspaceMotion } from '../design-system/motionPrimitives'
import { NAV, canSee, isCurrent, isListed } from './nav'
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

/** The rail's collapsed state, kept across visits (localStorage; a private window keeps it for the session). */
export const RAIL_COLLAPSED_KEY = 'xray.rail.collapsed'

function useCollapsedRail(): [boolean, (collapsed: boolean) => void] {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(RAIL_COLLAPSED_KEY) === '1'
    } catch {
      return false
    }
  })
  const set = useCallback((next: boolean) => {
    setCollapsed(next)
    try {
      localStorage.setItem(RAIL_COLLAPSED_KEY, next ? '1' : '0')
    } catch {
      // Storage unavailable: the choice holds until the page is closed.
    }
  }, [])
  return [collapsed, set]
}

/** Routes whose screens show simulated markets, never observations (decision 59). */
const SIMULATION_ROUTES = ['/simulyator']

/** In the collapsed rail a destination's name is its tooltip (hover and keyboard focus); expanded, the label shows. */
function RailTip({ show, label, children }: { show: boolean; label: string; children: ReactElement }) {
  if (!show) return children
  return (
    <Tooltip content={label} placement="end" delay={300}>
      {/* Focusable needs a child that forwards its ref to a focusable element and spreads its props: NavLink renders
          an <a> and does both (its type is narrowed to intrinsic elements only). */}
      <Focusable>{children as ReactElement<DOMAttributes<FocusableElement>, string>}</Focusable>
    </Tooltip>
  )
}

function Navigation({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const { can } = useAuth()
  const { pathname } = useLocation()
  const copy = onNavigate ? 'drawer' : 'rail'
  return (
    // One layout group per copy of the navigation (rail, drawer): the current marker moves within its own copy.
    <LayoutGroup id={`nav-${copy}`}>
      <nav id={onNavigate ? undefined : 'ws-nav'} aria-label="Ish maydoni bo‘limlari" className={styles.nav}>
        {NAV.map((group, index) => {
          const items = group.items.filter((item) => canSee(can, item) && isListed(item))
          if (!items.length) return null
          const labelId = `nav-${copy}-group-${index}`
          const simulated = items.some((item) => SIMULATION_ROUTES.includes(item.to) && isCurrent(item, pathname))
          return (
            <div key={group.label} className={styles.navGroup} data-simulated={simulated || undefined}>
              <p id={labelId} className={styles.navGroupLabel}>
                {group.label}
              </p>
              {/* The spine runs through the group's destinations (and the simulation context below them). */}
              <div className={styles.navBody}>
                <ul aria-labelledby={labelId}>
                  {items.map((item) => {
                    const current = isCurrent(item, pathname)
                    // A page inside the section (an episode, a run): the section is current, the page is not its root.
                    const nested = current && pathname !== item.to
                    return (
                      <li key={item.to}>
                        <RailTip show={collapsed} label={item.label}>
                          <NavLink
                            to={item.to}
                            className={styles.navItem}
                            data-current={current || undefined}
                            aria-current={current ? (nested ? 'true' : 'page') : undefined}
                            onClick={onNavigate}
                          >
                            <span className={styles.navTick} aria-hidden="true" />
                            {current && (
                              // Shared layout: the marker travels along the spine from the previous destination.
                              <motion.span
                                layoutId="nav-current"
                                className={styles.navMarker}
                                transition={{ duration: motionS('control'), ease: EASE_STANDARD }}
                                aria-hidden="true"
                              />
                            )}
                            {nested && <span className={styles.navBranch} aria-hidden="true" />}
                            <Icon name={item.icon} size={20} filled={current} />
                            <span className={styles.navLabel}>{item.label}</span>
                          </NavLink>
                        </RailTip>
                      </li>
                    )
                  })}
                </ul>
                {simulated && (
                  <p className={styles.simContext}>
                    <span className={styles.simFull}>Simulyatsiya — kuzatuv emas</span>
                    <span className={styles.simShort} aria-hidden="true">
                      SIM
                    </span>
                  </p>
                )}
              </div>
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
  const [collapsed, setCollapsed] = useCollapsedRail()
  const { pathname } = useLocation()

  return (
    // Motion follows the app's reduced-motion setting as well as the OS one.
    <WorkspaceMotion>
    <div className={styles.shell} data-density="compact">
      <a className={styles.skip} href="#ws-main">
        Asosiy mazmunga o‘tish
      </a>
      <aside className={styles.rail} data-collapsed={collapsed || undefined}>
        <NavLink to="/" className={styles.brand} aria-label={`${PRODUCT_NAME}, ochiq sahifa`}>
          <span className={styles.brandName}>{PRODUCT_NAME}</span>
        </NavLink>
        <Navigation collapsed={collapsed} />
        <RailTip show={collapsed} label="Menyuni yoyish">
          <button
            type="button"
            className={styles.railToggle}
            aria-controls="ws-nav"
            aria-expanded={!collapsed}
            aria-label={collapsed ? 'Menyuni yoyish' : undefined}
            onClick={() => setCollapsed(!collapsed)}
          >
            <Icon name={collapsed ? 'chevron-right' : 'chevron-left'} size={16} />
            <span className={styles.navLabel}>Menyuni yig‘ish</span>
          </button>
        </RailTip>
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
