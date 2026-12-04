/**
 * Puts its children into the shell's top bar, between the product name and the account menu (F2e: the market ticker
 * on /monitoring). Renders nothing outside the shell or while the slot is not mounted. On phones (under 768 px) the
 * slot is hidden: a page shows its content under the top bar there instead.
 */
import { useContext, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { TopbarSlotContext } from './topbarSlot'

export function TopbarPortal({ children }: { children: ReactNode }) {
  const slot = useContext(TopbarSlotContext)
  return slot ? createPortal(children, slot) : null
}
