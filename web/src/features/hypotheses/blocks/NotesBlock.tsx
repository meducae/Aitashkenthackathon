/**
 * Notes and review history of an investigation (directive 09 §13): analysts' reviews of evaluations and their
 * records, newest first, each with who wrote it, when, about what and its state. A note never changes an evaluation's
 * status; it is kept in the history. Read-only; the host adds its own write controls through `footer`.
 */
import type { ReactNode } from 'react'
import { Badge } from '../../../design-system/components'
import { formatDateTime, formatNumber } from '../../../lib/format'
import { DataClassBadge } from '../../shared/DataClassBadge'
import styles from '../HypothesesPage.module.css'
import { BlockHeading } from './BlockHeading'
import type { HeadingLevel, NoteView } from './types'

export interface NotesBlockProps {
  notes: readonly NoteView[]
  footer?: ReactNode
  title?: string
  headingLevel?: HeadingLevel
}

export function NotesBlock({ notes, footer, title, headingLevel }: NotesBlockProps) {
  // Newest first, by the instant (timestamps may carry different offsets).
  const sorted = [...notes].sort((a, b) => Date.parse(b.at) - Date.parse(a.at))
  return (
    <div className={styles.block}>
      {title && <BlockHeading level={headingLevel}>{title}</BlockHeading>}
      {sorted.length === 0 ? (
        <p className={styles.muted}>Hali izoh yoki yozuv yo‘q.</p>
      ) : (
        <ol className={styles.plain} aria-label={`Izohlar tarixi (${formatNumber(sorted.length)})`}>
          {sorted.map((n) => (
            <li key={n.id} className={styles.item}>
              <p className={styles.inline}>
                <strong className={styles.itemTitle}>{n.kind}</strong>
                {n.subject && <span className={styles.muted}>{n.subject}</span>}
                {n.dataClass && <DataClassBadge value={n.dataClass} size="sm" />}
                {(n.tags ?? []).map((t) => (
                  <Badge key={t.label} size="sm" tone={t.tone}>
                    {t.label}
                  </Badge>
                ))}
              </p>
              <p className={styles.text}>{n.text}</p>
              <p className={styles.muted}>
                {n.author ?? 'tizim'} · <time dateTime={n.at}>{formatDateTime(n.at)}</time>
              </p>
            </li>
          ))}
        </ol>
      )}
      {footer}
    </div>
  )
}
