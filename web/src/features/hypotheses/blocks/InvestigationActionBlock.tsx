/**
 * The investigation action queue: evidence requests in the engine's priority order (what to obtain, which hypotheses
 * it separates, for which period, whether the platform has it, and its review state with history), then the
 * analytical actions. Read-only without `onReview`; with it, each request offers its next review states. The system
 * never contacts an enterprise: a review records what an authorised person did.
 */
import { useState } from 'react'
import { Badge, Button, VisuallyHidden } from '../../../design-system/components'
import { formatDate, formatDateTime, formatNumber } from '../../../lib/format'
import styles from '../HypothesesPage.module.css'
import { NEXT_REVIEW, REVIEW_STATUS_UZ } from '../model'
import { BlockHeading } from './BlockHeading'
import type { HeadingLevel, RequestView, ReviewStatus } from './types'

export interface InvestigationActionBlockProps {
  requests: readonly RequestView[]
  analytical?: readonly { id: string; label: string; reason: string; hypotheses: readonly string[] }[]
  note?: string | null
  /** Records a review transition; the block is read-only when absent. */
  onReview?: (requestId: string, to: ReviewStatus) => void
  onSelectHypothesis?: (id: string) => void
  title?: string
  headingLevel?: HeadingLevel
}

const REVIEW_TONE: Record<ReviewStatus, 'neutral' | 'info' | 'warning' | 'success'> = {
  proposed: 'neutral',
  requested: 'info',
  received: 'info',
  under_review: 'warning',
  accepted: 'success',
  rejected: 'neutral',
  not_needed: 'neutral',
}

export function InvestigationActionBlock({ requests, analytical = [], note, onReview, onSelectHypothesis, title, headingLevel }: InvestigationActionBlockProps) {
  return (
    <div className={styles.block}>
      {title && <BlockHeading level={headingLevel}>{title}</BlockHeading>}
      {note && <p className={styles.note}>{note}</p>}
      {requests.length === 0 ? (
        <p className={styles.muted}>Ochiq dalil so‘rovi yo‘q.</p>
      ) : (
        <ol className={styles.queue} aria-label="Dalil so‘rovlari">
          {requests.map((r) => (
            <RequestItem key={r.id} r={r} onReview={onReview} onSelectHypothesis={onSelectHypothesis} />
          ))}
        </ol>
      )}
      {analytical.length > 0 && (
        <details>
          <summary className={styles.muted}>Analitik harakatlar ({formatNumber(analytical.length)})</summary>
          <ul className={styles.plain}>
            {analytical.map((a) => (
              <li key={a.id} className={styles.text}>
                {a.label} <span className={styles.muted}>· {a.hypotheses.join(', ')} · {a.reason}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

function RequestItem({ r, onReview, onSelectHypothesis }: { r: RequestView; onReview?: (id: string, to: ReviewStatus) => void; onSelectHypothesis?: (id: string) => void }) {
  const [historyOpen, setHistoryOpen] = useState(false)
  const next = NEXT_REVIEW[r.status]
  return (
    <li className={styles.queueItem}>
      <span className={styles.rank}>
        <VisuallyHidden>Navbat </VisuallyHidden>
        {formatNumber(r.rank)}
      </span>
      <div className={styles.stack}>
        <p className={styles.itemTitle}>{r.evidence}</p>
        <p className={styles.inline}>
          <Badge size="sm" tone={REVIEW_TONE[r.status]}>
            {REVIEW_STATUS_UZ[r.status]}
          </Badge>
          <span className={styles.muted}>
            {r.availability} · {formatDate(r.period.start)} – {formatDate(r.period.end)}
          </span>
        </p>
        <p className={styles.inline}>
          {r.hypotheses.map((h) =>
            onSelectHypothesis ? (
              <button key={h} type="button" className={styles.chip} onClick={() => onSelectHypothesis(h)}>
                {h}
              </button>
            ) : (
              <code key={h} className={styles.code}>
                {h}
              </code>
            ),
          )}
          {r.distinguishes.length > 0 && <span className={styles.muted}>ajratadi: {r.distinguishes.join(', ')}</span>}
        </p>
        <details>
          <summary className={styles.muted}>Nega kerak</summary>
          <p className={styles.text}>{r.reason}</p>
          {(r.expectedValue || r.priorityReason) && (
            <p className={styles.note}>
              {r.expectedValue ? `Kutilgan foyda: ${r.expectedValue}` : ''}
              {r.expectedValue && r.priorityReason ? ' · ' : ''}
              {r.priorityReason ? `navbat sababi: ${r.priorityReason}` : ''}
            </p>
          )}
        </details>
        {((onReview && next.length > 0) || r.history.length > 0) && (
          <span className={styles.actions}>
            {onReview &&
              next.map((s) => (
                <Button key={s} size="sm" variant="secondary" onPress={() => onReview(r.id, s)}>
                  {REVIEW_STATUS_UZ[s]}
                </Button>
              ))}
            {r.history.length > 0 && (
              <Button size="sm" variant="tertiary" onPress={() => setHistoryOpen((o) => !o)} aria-expanded={historyOpen}>
                Tarix ({formatNumber(r.history.length)})
              </Button>
            )}
          </span>
        )}
        {historyOpen && r.history.length > 0 && (
          <ol className={styles.list}>
            {r.history.map((h, i) => (
              <li key={`${h.at}:${i}`}>
                {formatDateTime(h.at)} · {h.actor ?? 'tizim'}: {h.from ? `${REVIEW_STATUS_UZ[h.from]} → ` : ''}
                {REVIEW_STATUS_UZ[h.to]}
                {h.note ? ` — ${h.note}` : ''}
                {h.evidenceId ? ` (dalil ${h.evidenceId.slice(0, 8)})` : ''}
              </li>
            ))}
          </ol>
        )}
      </div>
    </li>
  )
}
