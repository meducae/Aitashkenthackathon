/**
 * One surveillance signal with everything directive 04 requires it to carry: observed values, threshold, baseline,
 * method and rule version, data quality, alternative explanations and the recommendation. A signal is a lead for an
 * analyst, never a finding of a violation; the card says so.
 */
import { type ReactNode, useState } from 'react'
import { Badge, Button, Disclosure } from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { PRIORITY, formatSignalValue, signalFieldLabel, signalKindLabel } from './present'
import type { SurveillanceSignal } from './types'
import styles from './UzexPage.module.css'

/** How far the engine could check an alternative explanation (surveillance module vocabulary). */
const ALTERNATIVE_STATUS: Record<string, string> = {
  supported: 'ma’lumot qo‘llaydi',
  tested: 'tekshirilgan',
  unresolved: 'hal qilinmagan',
  unavailable: 'tekshirish uchun ma’lumot yo‘q',
}
const SHOWN_KEYS = new Set(['explanation', 'status', 'detail'])
/** Evidence ids shown before "show all": a stored signal can cite every observation of its segment (100+). */
const EVIDENCE_SHOWN = 6

/** The observations a signal rests on: their number, the first few ids and, on request, all of them. */
function Evidence({ ids }: { ids: readonly string[] }) {
  const [all, setAll] = useState(false)
  if (!ids.length) {
    return <p className={styles.muted}>Dalil qatorlari: –</p>
  }
  const shown = all ? ids : ids.slice(0, EVIDENCE_SHOWN)
  return (
    <div className={styles.evidence}>
      <p className={styles.muted}>
        Dalil qatorlari ({formatNumber(ids.length)}): <code>{shown.join(', ')}</code>
        {!all && ids.length > EVIDENCE_SHOWN && ' …'}
      </p>
      {ids.length > EVIDENCE_SHOWN && (
        <Button size="sm" variant="tertiary" onPress={() => setAll(!all)}>
          {all ? 'Qisqartirish' : `Barchasini ko‘rsatish (${formatNumber(ids.length)})`}
        </Button>
      )}
    </div>
  )
}

function KeyValues({ title, values }: { title: string; values: Record<string, number | string | null> }) {
  const entries = Object.entries(values)
  if (!entries.length) return null
  return (
    <div className={styles.kv}>
      <p className={styles.kvTitle}>{title}</p>
      <dl>
        {entries.map(([key, value]) => (
          <div key={key}>
            <dt>{signalFieldLabel(key)}</dt>
            <dd>{formatSignalValue(key, value)}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

export function SignalCard({
  signal,
  lineage,
  showEvidence = false,
  headingLevel = 4,
  actions,
}: {
  signal: SurveillanceSignal
  /** Lineage already summarised by the host (an uploaded file's line ranges). */
  lineage?: string
  /** Show the signal's stored evidence observation ids (count, first few, all on request). */
  showEvidence?: boolean
  headingLevel?: 3 | 4
  /** The host's actions for this signal (e.g. opening an investigation), shown in the card's footer. */
  actions?: ReactNode
}) {
  const priority = PRIORITY[signal.priority_tier]
  const Heading = `h${headingLevel}` as const
  return (
    <article className={styles.signal} aria-label={signal.title}>
      <header className={styles.signalHead}>
        <Heading className={styles.signalTitle}>{signal.title}</Heading>
        <div className={styles.badges}>
          <Badge tone={priority.tone} size="sm">
            {priority.label}
          </Badge>
          <DataClassBadge value={signal.data_class} size="sm" />
        </div>
      </header>
      <p className={styles.muted}>
        {signalKindLabel(signal.kind)} · {signal.entity_label ?? '–'} · {formatDate(signal.start_date)} –{' '}
        {formatDate(signal.end_date)}
      </p>
      <div className={styles.kvGrid}>
        <KeyValues title="Kuzatilgan qiymatlar" values={signal.observed} />
        <KeyValues title="Chegara" values={signal.threshold} />
        <KeyValues title="Taqqoslash bazasi" values={signal.baseline} />
        <KeyValues title="Ma’lumot sifati" values={signal.data_quality} />
      </div>
      <p className={styles.method}>
        <strong>Usul:</strong> {signal.method} <code>{signal.rule_version}</code>
      </p>
      {signal.alternatives.length > 0 && (
        <Disclosure title={`Muqobil izohlar (${signal.alternatives.length})`} headingLevel={4}>
          <ul className={styles.alternatives}>
            {signal.alternatives.map((alt, i) => (
              <li key={i}>
                <span>
                  <strong>{alt.explanation ?? `Izoh ${i + 1}`}</strong>
                  {alt.status && <span className={styles.muted}> · {ALTERNATIVE_STATUS[alt.status] ?? alt.status}</span>}
                </span>
                {alt.detail && <span className={styles.muted}>{alt.detail}</span>}
                {Object.entries(alt)
                  .filter(([k]) => !SHOWN_KEYS.has(k))
                  .map(([k, v]) => (
                    <span key={k} className={styles.muted}>
                      <code>{k}</code>: {v}
                    </span>
                  ))}
              </li>
            ))}
          </ul>
        </Disclosure>
      )}
      <p className={styles.recommendation}>
        <strong>Tavsiya:</strong> {signal.recommendation_uz}
      </p>
      {lineage !== undefined && (
        <p className={styles.muted}>
          Dalil qatorlari: <code>{lineage || '–'}</code>
        </p>
      )}
      {lineage === undefined && showEvidence && <Evidence ids={signal.evidence_observation_ids} />}
      {actions && <div className={styles.signalActions}>{actions}</div>}
      <p className={styles.disclaimer}>Signal — tahlilchi uchun yo‘nalish, huquqbuzarlik xulosasi emas.</p>
    </article>
  )
}
