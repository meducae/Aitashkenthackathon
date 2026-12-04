/**
 * Signals linked to a case, each with the engine's tier and a way back to the matrix or episode it came from. A member
 * who may edit can pin a signal as evidence: the server freezes it with its run, rule versions and cited observations,
 * so later reruns never change what the case relied on.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, Link, Notice } from '../../design-system/components'
import { formatDate, formatDateTime } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { useAddEvidence } from './api'
import { signalKindLabel } from '../uzex/present'
import { signalDrilldown, TIER } from './model'
import styles from './CasePage.module.css'
import type { CaseDetail, CaseSignalOut } from './types'

function PinSignal({ caseId, signal }: { caseId: string; signal: CaseSignalOut }) {
  const add = useAddEvidence(caseId)
  const [pinned, setPinned] = useState(false)
  return (
    <div className={styles.actions}>
      {add.isError && (
        <Notice tone="critical" live="auto">
          {problemMessage(add.error)}
        </Notice>
      )}
      {pinned && !add.isPending && (
        <span className={styles.muted} role="status">
          Dalil sifatida saqlandi.
        </span>
      )}
      <Button
        variant="tertiary"
        size="sm"
        iconStart="document"
        isLoading={add.isPending}
        onPress={() =>
          add.mutate(
            { kind: 'signal_snapshot', title: `Signal: ${signal.title}`.slice(0, 200), signal_id: signal.signal_id },
            { onSuccess: () => setPinned(true) },
          )
        }
      >
        Dalil sifatida saqlash
      </Button>
    </div>
  )
}

export function SignalsPanel({ detail }: { detail: CaseDetail }) {
  if (detail.signals.length === 0) {
    return <p className={styles.muted}>Tekshiruv qo‘lda ochilgan: bog‘langan signal yo‘q.</p>
  }
  const canEdit = detail.permissions.includes('edit')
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
              {signalKindLabel(s.kind)} · {formatDate(s.period_start)} — {formatDate(s.period_end)} · bog‘langan{' '}
              {formatDateTime(s.linked_at)}
            </p>
            {drill.map((d) => (
              <Link key={d.href} href={d.href} variant="standalone">
                {d.label}
              </Link>
            ))}
            {canEdit && <PinSignal caseId={detail.id} signal={s} />}
          </li>
        )
      })}
    </ul>
  )
}
