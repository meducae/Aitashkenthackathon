/**
 * The inspector beside the canvas: the evidence of the selected block (the stored results it cites: data class,
 * dataset, method, quality notes and source references) or, with nothing selected, of the whole answer, then the
 * run's exports. It states what the server's number check establishes and what it does not.
 */
import { useMemo } from 'react'
import { Button } from '../../design-system/components'
import { Swap } from '../../design-system/motionPrimitives'
import { EvidencePanel } from './EvidencePanel'
import { type Block, EVIDENCE_PANEL_ID, NUMBER_CHECK_NOTE, blockName, blockResultIds, turnResultIds } from './model'
import styles from './Analyst.module.css'

interface InspectorProps {
  blocks: readonly Block[]
  selected: number | null
  runId: string | null
  onClear: () => void
}

export function Inspector({ blocks, selected, runId, onClear }: InspectorProps) {
  const block = selected !== null ? blocks[selected] : undefined
  const ids = useMemo(() => (block ? blockResultIds(block) : turnResultIds(blocks)), [block, blocks])
  return (
    <aside id={EVIDENCE_PANEL_ID} tabIndex={-1} className={styles.evidencePanel} aria-label="Dalillar va manbalar">
      <h2 className={styles.panelTitle}>Dalillar va manbalar</h2>
      <div className={styles.inspectorScope}>
        <span className={styles.muted}>{block ? blockName(block) : 'Butun javob'}</span>
        {block ? (
          <Button size="sm" variant="tertiary" onPress={onClear}>
            Butun javob
          </Button>
        ) : null}
      </div>
      <Swap swapKey={selected === null ? 'turn' : `block-${selected}`}>
        <EvidencePanel resultIds={ids} runId={runId} />
      </Swap>
      <p className={styles.muted}>{NUMBER_CHECK_NOTE}</p>
    </aside>
  )
}
