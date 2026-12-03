/**
 * Mezon's state in the AI analyst (directive 15 §20, decision 74): the one place that maps the analyst's real states to
 * the instrument's three. docs/design/MASCOT.md points here; features/mezon holds no copy.
 *
 * | §20 state | When | Mezon |
 * | Idle | no run and no answer on the canvas | kutish |
 * | Data retrieval | the run is connecting or started, no tool step yet | tanlash, key = the run |
 * | Analytics execution | a tool step started (the last one) | tanlash, key = its call id: one turn per real step |
 * | Evidence evaluation | the run is active and blocks are arriving | tanlash, key = blocks of the run: one turn |
 * | Result presentation | the answer cites stored results and all have loaded with rows; no blocking limitation | dalil_tayyor |
 * | Insufficient information | no cited result, an empty one, a blocking limitation, a run a limit stopped | kutish |
 * | Recoverable error | a failed run, a cited result that failed to load, the analyst not configured | kutish |
 *
 * A block opened in the inspector is tanlash with that block's key, until the inspector returns to the whole answer.
 * dalil_tayyor never follows an error, an empty result or a refusal. Pure; no I/O.
 */
import type { MezonState } from '../mezon'
import { type Block, type LiveRun, isActive } from './model'

/** The load state of the stored results the shown answer cites. */
export type EvidenceState = 'none' | 'loading' | 'ready' | 'empty' | 'error'

export interface AnalystMezonInput {
  configured: boolean
  /** The session's live run, finished or not; null when the canvas shows a stored answer only. */
  run: LiveRun | null
  /** The blocks of the answer on the canvas. */
  blocks: readonly Block[]
  evidence: EvidenceState
  /** The index of the block open in the inspector; null: the whole answer. */
  inspected: number | null
}

export interface AnalystMezon {
  state: MezonState
  selectionKey?: string
}

export function analystMezon({ configured, run, blocks, evidence, inspected }: AnalystMezonInput): AnalystMezon {
  if (!configured) return { state: 'kutish' }
  if (run && isActive(run)) {
    const id = run.runId ?? 'connecting'
    if (run.blocks.length > 0) return { state: 'tanlash', selectionKey: `blocks:${id}` }
    const step = run.tools[run.tools.length - 1]
    return { state: 'tanlash', selectionKey: step ? `step:${step.callId}` : `run:${id}` }
  }
  if (run?.status === 'failed') return { state: 'kutish' }
  if (run?.status === 'cancelled' && run.cancelReason !== 'user') return { state: 'kutish' } // a limit stopped it
  if (inspected !== null && blocks[inspected]) return { state: 'tanlash', selectionKey: `block:${inspected}` }
  if (blocks.some((b) => b.type === 'limitation' && b.severity === 'blocking')) return { state: 'kutish' }
  return { state: evidence === 'ready' ? 'dalil_tayyor' : 'kutish' }
}

/** The evidence state from the cited results' queries: ready only when every one loaded and holds rows. */
export function evidenceState(results: readonly { isError: boolean; isPending: boolean; data?: { row_count: number } }[]): EvidenceState {
  if (results.length === 0) return 'none'
  if (results.some((r) => r.isError)) return 'error'
  if (results.some((r) => r.isPending || !r.data)) return 'loading'
  return results.every((r) => (r.data?.row_count ?? 0) > 0) ? 'ready' : 'empty'
}
