/**
 * The operational workspace shell: compact density, light flat surfaces (UZEX-final principles), a navigation rail,
 * a top bar with the data-provenance context and the account menu. Pages render their own header inside <main>.
 *
 * Directive 15 §7: on desktops the rail is a floating sidebar, inset from the viewport, that the user resizes by its
 * right edge or folds to its icon axis; width and fold are kept per browser (useSidebarPrefs). Tablets get the icon
 * rail only (§10). The workspace is the grid's second column, so it never sits under the sidebar and resizes with it.
 *
 * Each workflow group is a named list of its destinations; the current one is highlighted, and a page inside a section
 * (an episode, a run) keeps that section current. No drawn spine, ticks or markers (the user's feedback of 4 December).
 * The rail folds to its icons (names in tooltips), and the choice is kept. On the simulator the group says
 * «Simulyatsiya — kuzatuv emas» (decision 59).
 */
import { lazy, Suspense, useEffect, useRef, useState, type CSSProperties, type DOMAttributes, type ReactElement } from 'react'
import { Focusable, type FocusableElement } from 'react-aria-components'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { useAuth } from '../app/auth'
import { PRODUCT_NAME, footer } from '../content'
import { Tooltip } from '../design-system/components'
import { Icon } from '../design-system/icons/Icon'
import { Swap, WorkspaceMotion } from '../design-system/motionPrimitives'
import { MobileNav } from './MobileNav'
import { NAV, canSee, isCurrent, isListed, type NavItem } from './nav'
import { RAIL_COLLAPSED_KEY } from './railPrefs'
import { TopbarSlotContext } from './topbarSlot'
import { SIDEBAR_WIDTH, clampWidth, useFoldedGroups, useMedia, useSidebarPrefs } from './useSidebarPrefs'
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
export { RAIL_COLLAPSED_KEY }

/** Tablets get the icon rail (directive 15 §10); phones the bottom navigation; desktops the resizable sidebar. */
const TABLET = '(min-width: 768px) and (max-width: 1279px)'
const PHONE = '(max-width: 767px)'
const KEY_STEP = 8
const KEY_STEP_LARGE = 32

/**
 * The sidebar's right edge (directive 15 §7.2): drag with pointer capture, or use the keyboard (arrows, Shift for
 * larger steps, Home and End for the limits, Enter folds). A drag moves only the shell's width variable, so no page
 * renders again until it is released; a double-click restores the default width.
 */
function ResizeHandle({
  width,
  onLive,
  onCommit,
  onFold,
}: {
  width: number
  onLive: (width: number | null) => void
  onCommit: (width: number) => void
  onFold: () => void
}) {
  const drag = useRef<{ x: number; width: number; last: number } | null>(null)
  const end = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = drag.current
    if (!d) return
    drag.current = null
    if (e.currentTarget.hasPointerCapture?.(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId)
    onLive(null)
    onCommit(d.last)
  }
  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label="Menyu kengligi"
      aria-valuemin={SIDEBAR_WIDTH.min}
      aria-valuemax={SIDEBAR_WIDTH.max}
      aria-valuenow={width}
      aria-valuetext={`${width} piksel`}
      tabIndex={0}
      className={styles.resizeHandle}
      onPointerDown={(e) => {
        if (e.button !== 0) return
        e.preventDefault()
        e.currentTarget.setPointerCapture?.(e.pointerId)
        drag.current = { x: e.clientX, width, last: width }
      }}
      onPointerMove={(e) => {
        const d = drag.current
        if (!d) return
        d.last = clampWidth(d.width + e.clientX - d.x, window.innerWidth)
        onLive(d.last)
        e.currentTarget.setAttribute('aria-valuenow', String(d.last))
      }}
      onPointerUp={end}
      onPointerCancel={end}
      onDoubleClick={() => onCommit(SIDEBAR_WIDTH.default)}
      onKeyDown={(e) => {
        const step = e.shiftKey ? KEY_STEP_LARGE : KEY_STEP
        const next =
          e.key === 'ArrowRight' ? width + step : e.key === 'ArrowLeft' ? width - step : e.key === 'Home' ? SIDEBAR_WIDTH.min : e.key === 'End' ? SIDEBAR_WIDTH.max : null
        if (e.key === 'Enter') {
          e.preventDefault()
          onFold()
        } else if (next !== null) {
          e.preventDefault()
          onCommit(next)
        }
      }}
    />
  )
}

/** Routes whose screens show simulated markets, never observations (decision 59). */
const SIMULATION_ROUTES = ['/simulyator']

/** The shown run's live context on those routes (directive 10 §04, GAPS 10.SIM): lazy, so the shell's chunk stays small. */
const SimulationNavContext = lazy(() => import('../features/simulator/SimulationNavContext'))

/** The simulation label alone: the rail's line while the run's context loads. */
function SimulationLabel() {
  return (
    <p className={styles.simContext}>
      <span className={styles.simFull}>Simulyatsiya — kuzatuv emas</span>
      <span className={styles.simShort} aria-hidden="true">
        SIM
      </span>
    </p>
  )
}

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

function Navigation({ collapsed = false }: { collapsed?: boolean }) {
  const { can } = useAuth()
  const { pathname } = useLocation()
  const visible = (items: readonly NavItem[]) => items.filter((item) => canSee(can, item) && isListed(item))
  const currentGroup = NAV.find((group) => visible(group.items).some((item) => isCurrent(item, pathname)))?.label ?? null
  const [folded, toggleGroup] = useFoldedGroups(pathname, currentGroup)
  return (
    <nav id="ws-nav" aria-label="Ish maydoni bo‘limlari" className={styles.nav}>
      {NAV.map((group, index) => {
        const items = visible(group.items)
        if (!items.length) return null
        const labelId = `nav-rail-group-${index}`
        const bodyId = `nav-rail-body-${index}`
        // The folded rail has no group names to open a group with, so it always shows every destination.
        const open = collapsed || !folded.has(group.label)
        const simulated = items.some((item) => SIMULATION_ROUTES.includes(item.to) && isCurrent(item, pathname))
        return (
          <div key={group.label} className={styles.navGroup} data-simulated={simulated || undefined}>
            {collapsed ? (
              <p id={labelId} className={styles.navGroupLabel}>
                {group.label}
              </p>
            ) : (
              // The group's name folds and unfolds its destinations (F2e); the chevron after it points down when open.
              <button
                type="button"
                id={labelId}
                className={styles.navGroupLabel}
                aria-expanded={open}
                aria-controls={bodyId}
                onClick={() => toggleGroup(group.label)}
              >
                <span>{group.label}</span>
                <Icon name="chevron-right" size={16} className={styles.navGroupCaret} />
              </button>
            )}
            {/* The group's destinations and, on the simulator, its context line under them. */}
            <div id={bodyId} className={styles.navBody} hidden={!open}>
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
                        >
                          <Icon name={item.icon} size={20} filled={current} />
                          <span className={styles.navLabel}>{item.label}</span>
                        </NavLink>
                      </RailTip>
                    </li>
                  )
                })}
              </ul>
              {simulated && (
                <Suspense fallback={<SimulationLabel />}>
                  <SimulationNavContext collapsed={collapsed} />
                </Suspense>
              )}
            </div>
          </div>
        )
      })}
    </nav>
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
  const [prefs, setPrefs] = useSidebarPrefs()
  const tablet = useMedia(TABLET)
  const phone = useMedia(PHONE)
  const collapsed = prefs.collapsed || tablet
  // The top bar's slot for a page's content (TopbarPortal), published through context once it mounts.
  const [topbarSlot, setTopbarSlot] = useState<HTMLDivElement | null>(null)
  // While the edge is dragged the width lives here only, as the shell's variable; the preference takes it on release.
  const [live, setLive] = useState<number | null>(null)
  const { pathname } = useLocation()
  const shellStyle = { '--ws-sidebar-w': collapsed ? undefined : `${live ?? prefs.width}px` } as CSSProperties

  return (
    // Motion follows the app's reduced-motion setting as well as the OS one.
    <WorkspaceMotion>
    <TopbarSlotContext.Provider value={topbarSlot}>
    <div className={styles.shell} data-density="compact" data-folded={collapsed || undefined} data-resizing={live !== null || undefined} style={shellStyle}>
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
            onClick={() => setPrefs({ collapsed: !prefs.collapsed })}
          >
            <Icon name={collapsed ? 'chevron-right' : 'chevron-left'} size={16} />
            <span className={styles.navLabel}>Menyuni yig‘ish</span>
          </button>
        </RailTip>
        {!collapsed && prefs.width !== SIDEBAR_WIDTH.default && (
          <button type="button" className={styles.railReset} onClick={() => setPrefs({ width: SIDEBAR_WIDTH.default })}>
            Standart kenglik
          </button>
        )}
        {!collapsed && (
          <ResizeHandle
            width={prefs.width}
            onLive={setLive}
            onCommit={(width) => setPrefs({ width })}
            onFold={() => setPrefs({ collapsed: true })}
          />
        )}
      </aside>
      <div className={styles.column}>
        <header className={styles.topbar}>
          <span className={styles.topbarBrand}>{PRODUCT_NAME}</span>
          <div ref={setTopbarSlot} className={styles.topbarSlot} />
          <AccountMenu />
        </header>
        <main id="ws-main" className={styles.main} tabIndex={-1}>
          {/* Another page (a section, or a drill-down such as matrix -> episode) fades in; filters and other search
              parameters keep the same page and never replay it. */}
          <Swap swapKey={pathname} className={styles.page}>
            <Outlet />
          </Swap>
        </main>
        {/* The shared disclaimer (one copy, content.ts), then what the workspace adds about its signals. */}
        <footer className={styles.footer}>
          {footer.disclaimer} Statistik signallar huquqiy xulosa emas: qarorni vakolatli tahlilchi qabul qiladi.
        </footer>
      </div>
      {/* Phones: the floating bottom bar and its «Ko‘proq» sheet (directive 15 §9). */}
      {phone && <MobileNav />}
    </div>
    </TopbarSlotContext.Provider>
    </WorkspaceMotion>
  )
}
