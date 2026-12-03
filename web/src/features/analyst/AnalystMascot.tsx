/**
 * Mezon in the AI analyst's header (decision 74, directive 15 §20): the optical instrument beside the answer, never over
 * a block, chart or table. Its state comes from the analyst's real state (mascotState.ts); in dalil_tayyor its
 * «Dalilni ochish» opens the evidence panel. The run's own status line still carries the meaning; the model is
 * decorative. three.js and the model load in Mezon's lazy chunk (docs/design/MASCOT.md).
 */
import { Mezon } from '../mezon'
import styles from './Analyst.module.css'
import { type AnalystMezonInput, analystMezon } from './mascotState'

/** Compact, so the header keeps the height of its text, and hidden on one-column screens, where it would take a row
 * above the question; the evidence panel is then directly under the answer. */
export function AnalystMascot({ onOpenEvidence, ...input }: AnalystMezonInput & { onOpenEvidence: () => void }) {
  const { state, selectionKey } = analystMezon(input)
  return (
    <span className={styles.headerMascot}>
      <Mezon
        state={state}
        selectionKey={selectionKey}
        size="compact"
        onOpenEvidence={state === 'dalil_tayyor' ? onOpenEvidence : undefined}
      />
    </span>
  )
}
