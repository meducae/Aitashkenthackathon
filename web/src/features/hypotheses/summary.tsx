/**
 * A compact hypotheses summary for the case page (lead's decision: not a tab in CasePage, a block beside
 * HypothesisEntry). It shows the hypotheses' states for the case's market event from its latest run and the open
 * evidence requests by rank, with a link into the workspace. It fetches by caseId. Nothing is drawn when there is no
 * event or run yet, or when the reader may not see the case's hypotheses: the entry offers the next step instead.
 */
import { formatNumber } from '../../lib/format'
import { Link } from '../../design-system/components'
import { useMarketEvents, useMatrix, useRecommendedActions } from './api'
import type { EvidenceRequest } from '../../api/generated/contracts'
import { stateTally } from './model'
import { RetrospectiveLabel, StatusBadge } from './parts'
import styles from './HypothesesPage.module.css'

const CLOSED_REQUEST: ReadonlySet<EvidenceRequest['review_status']> = new Set(['accepted', 'rejected', 'not_needed'])

export function HypothesisSummary({ caseId, headingLevel = 3 }: { caseId: string; headingLevel?: 2 | 3 }) {
  const eventsQ = useMarketEvents(caseId)
  const event = eventsQ.data?.[0] ?? null
  const matrixQ = useMatrix(caseId, event?.event_id ?? null)
  const run = matrixQ.data?.run ?? null
  const actionsQ = useRecommendedActions(caseId, run?.run_id ?? null)
  if (!event || !matrixQ.data || !run) return null
  const tally = stateTally(matrixQ.data.rows)
  const open = (actionsQ.data?.evidence_requests ?? []).filter((r) => !CLOSED_REQUEST.has(r.review_status)).sort((a, b) => a.priority_rank - b.priority_rank)
  const Heading = headingLevel === 2 ? 'h2' : 'h3'
  const href = `/tekshiruvlar/${encodeURIComponent(caseId)}/gipotezalar`
  return (
    <section className={styles.block} aria-labelledby={`hyp-summary-${caseId}`}>
      <Heading id={`hyp-summary-${caseId}`} className={styles.blockTitle}>
        Gipotezalar
      </Heading>
      {run.retrospective && <RetrospectiveLabel compact />}
      <ul className={styles.plain} aria-label="Gipotezalar holati">
        {tally.map(({ p, ids }) => (
          <li key={p.label} className={styles.inline}>
            <StatusBadge p={p} />
            <span className={styles.figure}>{formatNumber(ids.length)}</span>
            <span className={styles.muted}>{ids.join(', ')}</span>
          </li>
        ))}
      </ul>
      {actionsQ.data && (
        <>
          <p className={styles.muted}>Ochiq dalil so‘rovlari: {formatNumber(open.length)}</p>
          {open.length > 0 && (
            <ol className={styles.list} aria-label="Ochiq dalil so‘rovlari">
              {open.slice(0, 3).map((r) => (
                <li key={r.request_id}>{r.requested_evidence_uz}</li>
              ))}
            </ol>
          )}
        </>
      )}
      <Link href={href}>Gipotezalar ish maydonini ochish</Link>
    </section>
  )
}
