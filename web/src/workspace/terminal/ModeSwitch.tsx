/**
 * The mode switch of the terminal toolbar: links to the other modes that carry the terminal state, so the product,
 * place, period and event chosen here hold there. The current mode is `aria-current="page"`.
 */
import { NavLink, useLocation } from 'react-router'
import { useAuth } from '../../app/auth'
import { Icon } from '../../design-system/icons/Icon'
import { TERMINAL_MODES, isModeAvailable, modeFor } from './modes'
import { useTerminalHref } from './useTerminalState'
import styles from './TerminalLayout.module.css'

export function ModeSwitch() {
  const { can } = useAuth()
  const href = useTerminalHref()
  const { pathname } = useLocation()
  const current = modeFor(pathname)
  const modes = TERMINAL_MODES.filter((m) => isModeAvailable(m) && can(m.permission))
  if (modes.length < 2) return null
  return (
    <nav aria-label="Terminal rejimlari" className={styles.modes}>
      <ul>
        {modes.map((m) => {
          const isCurrent = current?.id === m.id
          return (
            <li key={m.id}>
              <NavLink
                to={href(m.path)}
                className={styles.mode}
                aria-current={isCurrent ? 'page' : undefined}
                data-current={isCurrent || undefined}
              >
                <Icon name={m.icon} size={16} />
                <span>{m.label}</span>
              </NavLink>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
