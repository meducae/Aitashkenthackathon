/**
 * Mezon in the AI analyst's header (GAPS 08.MAS, decisions 30-31). Decorative: the run's own status line carries the
 * meaning. Idle on the start screen, thinking while the question runs, presenting once the answer streams or is shown,
 * warning when a limit stopped the run or the answer carries a material limitation, error when the run failed or the
 * analyst is not configured. The 3D engine loads in Mezon's lazy chunk (docs/design/MASCOT.md).
 */
import { useSyncExternalStore } from 'react'
import { Mascot } from '../mascot'
import { type AnalystMascotInput, analystMascotState } from './mascotState'

// Under 640 px Mezon is the static picture at any size (MASCOT.md), so phones get the small one.
const WIDE = '(min-width: 640px)'
const media = () => (typeof window.matchMedia === 'function' ? window.matchMedia(WIDE) : null)

function useWide(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const m = media()
      m?.addEventListener('change', onChange)
      return () => m?.removeEventListener('change', onChange)
    },
    () => media()?.matches ?? false,
    () => false,
  )
}

export function AnalystMascot(props: AnalystMascotInput) {
  return <Mascot state={analystMascotState(props)} size={useWide() ? 'md' : 'sm'} />
}
