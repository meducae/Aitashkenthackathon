/**
 * Mezon in the AI analyst's header (GAPS 08.MAS, decisions 30-31). Decorative: the run's own status line carries the
 * meaning. Idle on the start screen, thinking while the question runs, presenting once the answer streams or is shown,
 * warning when a limit stopped the run or the answer carries a material limitation, error when the run failed or the
 * analyst is not configured. The 3D engine loads in Mezon's lazy chunk (docs/design/MASCOT.md).
 */
import { Mascot } from '../mascot'
import { type AnalystMascotInput, analystMascotState } from './mascotState'

/** Small at every width, so the header keeps the height of its text (docs/design/MASCOT.md: never beside charts). */
export function AnalystMascot(props: AnalystMascotInput) {
  return <Mascot state={analystMascotState(props)} size="sm" />
}
