/**
 * The top bar's slot element (F2e), published by the shell through context. The shell sets it with a callback ref, so
 * a portal follows the element as it mounts and unmounts; it is null outside the shell and before the slot mounts.
 */
import { createContext } from 'react'

export const TopbarSlotContext = createContext<HTMLElement | null>(null)
