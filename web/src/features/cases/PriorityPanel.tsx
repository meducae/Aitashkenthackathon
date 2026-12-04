/**
 * Why the case sits where it does in the queue: the case_priority rule's tier computed from the linked signals, the
 * rule lines that decided it and every contributing signal. Data reliability is listed apart and never moves the tier.
 * The tier orders work; it is not a probability. The queue itself follows the analyst's priority.
 */
import { Badge } from '../../design-system/components'
import { formatDate } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { signalKindLabel } from '../uzex/present'
import { ENGINE_LABEL, PRIORITY, TIER } from './model'
import styles from './CasePage.module.css'
import type { CaseDetail } from './types'

export function PriorityPanel({ detail }: { detail: CaseDetail }) {
  const a = detail.priority_assessment
  const assessed = a.tier ? PRIORITY[a.tier] : null
  return (
    <div className={styles.stack}>
      <p className={styles.badges}>
        {assessed ? (
          <Badge tone={assessed.tone} icon={assessed.icon}>
            Hisoblangan daraja: {assessed.label}
          </Badge>
        ) : (
          <Badge tone="neutral" icon="info">
            Daraja hisoblanmagan
          </Badge>
        )}
        <span className={styles.muted}>
          Qoida <code>case_priority</code> v{a.rule_version}
        </span>
      </p>
      {a.tier !== null && a.tier !== detail.priority && (
        <p className={styles.muted}>
          Tahlilchi belgilagan ustuvorlik: {PRIORITY[detail.priority].label}; navbat shu bo‘yicha tartiblanadi.
        </p>
      )}
      <ul className={styles.facts} aria-label="Qoida asoslari">
        {a.reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
      {a.contributors.length > 0 && (
        <>
          <h3 className={styles.subhead}>Hissa qo‘shgan signallar ({a.contributors.length})</h3>
          <ul className={styles.signals}>
            {a.contributors.map((c) => {
              const tier = TIER[c.tier] ?? null
              return (
                <li key={c.signal_key ?? c.signal_id ?? c.reason} className={styles.signal}>
                  <div className={styles.signalHead}>
                    <span>{c.reason}</span>
                    <span className={styles.badges}>
                      {tier && (
                        <Badge size="sm" tone={tier.tone} icon={tier.icon}>
                          {tier.label}
                        </Badge>
                      )}
                      <DataClassBadge value={c.data_class} size="sm" />
                    </span>
                  </div>
                  <p className={styles.muted}>
                    {signalKindLabel(c.kind)} · {ENGINE_LABEL[c.engine] ?? c.engine}
                    {c.period_start ? ` · ${formatDate(c.period_start)} — ${formatDate(c.period_end)}` : ''}
                  </p>
                </li>
              )
            })}
          </ul>
        </>
      )}
      {a.reliability.length > 0 && (
        <>
          <h3 className={styles.subhead}>Ma’lumot ishonchliligi (darajani o‘zgartirmaydi)</h3>
          <ul className={styles.facts}>
            {a.reliability.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </>
      )}
      <p className={styles.muted}>{a.note}</p>
    </div>
  )
}
