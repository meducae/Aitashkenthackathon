/**
 * The sources' freshness at a glance (08.S10): one compact row per source with its status colour, the newest
 * observation in the current snapshot, the expected cadence and the age, stale sources first. Every value comes
 * from GET /sources/sources (the server's freshness reading); nothing is computed here but the order and counts.
 */
import { formatDate, formatNumber } from '../../lib/format'
import type { SourceOut } from './api'
import { FRESHNESS, cadenceLabel, look } from './model'
import styles from './SourcesPage.module.css'

const ORDER: Record<string, number> = { stale: 0, fresh: 1, static: 2, never: 3 }

export function FreshnessBoard({ sources }: { sources: readonly SourceOut[] }) {
  if (!sources.length) return null
  const rows = [...sources].sort(
    (a, b) => (ORDER[a.freshness.status] ?? 9) - (ORDER[b.freshness.status] ?? 9) || a.name.localeCompare(b.name),
  )
  const counts = Object.keys(FRESHNESS)
    .map((status) => [status, sources.filter((s) => s.freshness.status === status).length] as const)
    .filter(([, n]) => n > 0)
  return (
    <section className={styles.board} aria-label="Manbalar yangiligi">
      <p className={styles.boardSummary}>
        {counts.map(([status, n]) => (
          <span key={status} className={styles.boardCount} data-status={status}>
            <span className={styles.dot} aria-hidden="true" />
            {look(FRESHNESS, status).label}: {formatNumber(n)}
          </span>
        ))}
      </p>
      <ul className={styles.boardRows} role="list">
        {rows.map((s) => {
          const f = s.freshness
          const status = look(FRESHNESS, f.status)
          return (
            <li key={s.id} className={styles.boardRow} data-status={f.status}>
              <span className={styles.dot} aria-hidden="true" />
              <span className={styles.boardName} title={s.name}>
                {s.name}
              </span>
              <span className={styles.boardDate}>{f.data_coverage_end ? formatDate(f.data_coverage_end) : '—'}</span>
              <span className={styles.boardMeta}>{cadenceLabel(f.expected_cadence)}</span>
              <span className={styles.boardMeta}>
                {f.age_days === null || f.age_days === undefined ? '—' : `${formatNumber(f.age_days)} kun`}
              </span>
              <span className={styles.boardStatus}>{status.label}</span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
