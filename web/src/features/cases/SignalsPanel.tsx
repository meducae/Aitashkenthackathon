/** Signals linked to a case, each with the engine's tier and a way back to the matrix or episode it came from. */
import { Badge, Link } from '../../design-system/components'
import { formatDate, formatDateTime } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { signalDrilldown, TIER } from './model'
import styles from './CasePage.module.css'
import type { CaseDetail } from './types'

export function SignalsPanel({ detail }: { detail: CaseDetail }) {
  if (detail.signals.length === 0) {
    return <p className={styles.muted}>Tekshiruv qo‘lda ochilgan: bog‘langan signal yo‘q.</p>
  }
  return (
    <ul className={styles.signals}>
      {detail.signals.map((s) => {
        const drill = signalDrilldown(s)
        const tier = TIER[s.priority_tier] ?? null
        return (
          <li key={s.signal_key} className={styles.signal}>
            <div className={styles.signalHead}>
              <strong>{s.title}</strong>
              <span className={styles.badges}>
                {tier && (
                  <Badge size="sm" tone={tier.tone} icon={tier.icon}>
                    {tier.label}
                  </Badge>
                )}
                <DataClassBadge value={s.data_class} size="sm" />
              </span>
            </div>
            <p className={styles.muted}>
              <code>{s.kind}</code> · {formatDate(s.period_start)} — {formatDate(s.period_end)} · bog‘langan{' '}
              {formatDateTime(s.linked_at)}
            </p>
            {drill.map((d) => (
              <Link key={d.href} href={d.href} variant="standalone">
                {d.label}
              </Link>
            ))}
          </li>
        )
      })}
    </ul>
  )
}
