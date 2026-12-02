/**
 * The as-of date of a figure ("holati: dd.mm.yyyy", the date of the latest observation it uses) and its source's
 * freshness from GET /sources/freshness. A stale source is flagged with its last observation and expected cadence, so
 * its figures never read as current. Staleness is the server's verdict; the client does not compute it.
 */
import { Badge, Notice } from '../../design-system/components'
import { formatDate } from '../../lib/format'
import styles from './AsOf.module.css'
import type { FreshnessOut } from './sourcesApi'

export function AsOf({ date, freshness, stale: staleRow }: { date: string | null | undefined; freshness?: FreshnessOut; stale?: boolean }) {
  const stale = staleRow ?? freshness?.status === 'stale'
  return (
    <span className={styles.asOf} data-stale={stale || undefined}>
      <span>holati: {formatDate(date)}</span>
      {stale && (
        <Badge size="sm" tone="warning">
          eskirgan
        </Badge>
      )}
    </span>
  )
}

/** Shown above figures from a stale source: they are the state on its last observation, not the current state. */
export function StaleNotice({ freshness, label }: { freshness: FreshnessOut | undefined; label: string }) {
  if (freshness?.status !== 'stale') return null
  return (
    <Notice tone="warning" title="Maʼlumot eskirgan">
      {label}: {freshness.note ?? `oxirgi kuzatuv ${formatDate(freshness.data_coverage_end)}`} Bu yerdagi ko‘rsatkichlar
      shu sanadagi holat, joriy holat emas.
    </Notice>
  )
}
