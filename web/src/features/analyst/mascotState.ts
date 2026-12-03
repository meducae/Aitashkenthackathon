/** Mezon's state in the AI analyst, from the analyst's own state (GAPS 08.MAS); see AnalystMascot. */
import type { MascotState } from '../mascot'
import { type Block, type LiveRun, isActive } from './model'

export interface AnalystMascotInput {
  configured: boolean
  run: LiveRun | null
  /** The blocks of the answer on the canvas. */
  blocks: readonly Block[]
}

export function analystMascotState({ configured, run, blocks }: AnalystMascotInput): MascotState {
  if (!configured) return 'error'
  if (run && isActive(run)) return run.blocks.length > 0 ? 'presenting' : 'thinking'
  if (run?.status === 'failed') return 'error'
  if (run?.status === 'cancelled' && run.cancelReason !== 'user') return 'warning' // a limit stopped it
  if (blocks.some((b) => b.type === 'limitation' && (b.severity ?? 'info') !== 'info')) return 'warning'
  return blocks.length > 0 ? 'presenting' : 'idle'
}
