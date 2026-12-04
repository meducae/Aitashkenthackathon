/**
 * An address under a workspace section that no view serves (an old link, a mistyped page): answered inside the shell,
 * so the navigation stays, with the page's single h1 and the way on, to the section the address names and to the
 * user's start page, each only if the user may open it. Every other unknown address keeps the public fallback to `/`
 * (directive 14 §8, D1). Loaded lazily (WorkspaceNotFoundRoute), so it adds nothing to the index chunk.
 */
import { useLocation } from 'react-router'
import { useAuth } from '../app/auth'
import { Link, StatePanel } from '../design-system/components'
import { Icon } from '../design-system/icons/Icon'
import { NAV, canSee, homeFor, isCurrent, isListed, type NavItem } from './nav'

export default function WorkspaceNotFound() {
  const { can } = useAuth()
  const { pathname } = useLocation()
  const open = NAV.flatMap((group) => group.items).filter((item) => canSee(can, item) && isListed(item))
  const home = homeFor(can)
  const ways = [open.find((item) => isCurrent(item, pathname)), open.find((item) => item.to === home)].filter(
    (item, index, all): item is NavItem => item !== undefined && all.indexOf(item) === index,
  )
  return (
    <StatePanel
      visual={<Icon name="search" size={40} />}
      title="Sahifa topilmadi"
      headingLevel={1}
      actions={ways.map((item) => (
        <Link key={item.to} href={item.to} variant="standalone">
          {item.label}
        </Link>
      ))}
    >
      <p>
        Ish maydonida <code>{pathname}</code> sahifasi yo‘q: havola eskirgan yoki manzil xato yozilgan bo‘lishi mumkin.
      </p>
    </StatePanel>
  )
}
