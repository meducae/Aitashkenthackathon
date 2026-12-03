/**
 * The investigation flow in one line (directive 09 §9): alert → market event → hypotheses → analytical tests →
 * evidence → missing information → next action, each step with its count from the APIs and a link to the block that
 * shows it. A step whose data has not arrived shows a dash, never a guessed number.
 */
import { Icon } from '../../../design-system/icons/Icon'
import { formatNumber } from '../../../lib/format'
import styles from '../HypothesesPage.module.css'
import type { FlowStep } from './types'

export interface InvestigationFlowBlockProps {
  steps: readonly FlowStep[]
  /** Opens a step's block; by default a step with a target is an in-page link. */
  onNavigate?: (target: string) => void
}

export function InvestigationFlowBlock({ steps, onNavigate }: InvestigationFlowBlockProps) {
  return (
    <nav aria-label="Tekshiruv oqimi" className={styles.flow}>
      <ol className={styles.flowList}>
        {steps.map((s, i) => {
          const body = (
            <>
              <span className={styles.flowCount}>{s.count === null ? '–' : formatNumber(s.count)}</span>
              <span className={styles.flowLabel}>{s.label}</span>
            </>
          )
          return (
            <li key={s.id} className={styles.flowStep}>
              {i > 0 && <Icon name="chevron-right" size={16} />}
              {s.target ? (
                <a
                  className={styles.flowLink}
                  href={`#${s.target}`}
                  onClick={
                    onNavigate
                      ? (e) => {
                          e.preventDefault()
                          onNavigate(s.target as string)
                        }
                      : undefined
                  }
                >
                  {body}
                </a>
              ) : (
                <span className={styles.flowLink}>{body}</span>
              )}
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
