/**
 * Status changes the server allows the current user on this case (CaseDetail.allowed_transitions). Every change needs a
 * rationale; a decision (escalation or closing) is recorded as a decision note and needs a reviewer.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Button, Dialog, Notice, TextArea, useToast } from '../../design-system/components'
import { useChangeStatus } from './api'
import { CLOSED_STATUSES, DECISION_STATUSES, STATUS, TRANSITION_ACTION, type CaseStatus } from './model'
import styles from './CasePage.module.css'
import type { CaseDetail } from './types'

function actionLabel(from: CaseStatus, to: CaseStatus): string {
  return to === 'in_review' && CLOSED_STATUSES.has(from) ? 'Qayta ochish' : TRANSITION_ACTION[to]
}

export function StatusActions({ detail }: { detail: CaseDetail }) {
  const toast = useToast()
  const change = useChangeStatus(detail.id)
  const [target, setTarget] = useState<CaseStatus | null>(null)
  const [rationale, setRationale] = useState('')
  if (detail.allowed_transitions.length === 0) return null

  const open = (to: CaseStatus) => {
    change.reset()
    setRationale('')
    setTarget(to)
  }
  const submit = () => {
    if (!target || !rationale.trim()) return
    change.mutate(
      { to: target, rationale: rationale.trim() },
      {
        onSuccess: (updated) => {
          setTarget(null)
          toast.show({ tone: 'success', title: `${updated.number}: ${STATUS[updated.status].label}` })
        },
      },
    )
  }
  const decision = target !== null && DECISION_STATUSES.has(target)

  return (
    <>
      <div className={styles.actions} role="group" aria-label="Holatni o‘zgartirish">
        {detail.allowed_transitions.map((to) => (
          <Button
            key={to}
            size="sm"
            variant={DECISION_STATUSES.has(to) ? 'secondary' : 'tertiary'}
            iconStart={STATUS[to].icon}
            onPress={() => open(to)}
          >
            {actionLabel(detail.status, to)}
          </Button>
        ))}
      </div>
      <Dialog
        title={target ? actionLabel(detail.status, target) : ''}
        isOpen={target !== null}
        onOpenChange={(o) => !o && setTarget(null)}
        isLocked={change.isPending}
        isDismissable={false}
        size="md"
        footer={(close) => (
          <div className={styles.footer}>
            <Button variant="tertiary" onPress={close} isDisabled={change.isPending}>
              Bekor qilish
            </Button>
            <Button variant="primary" onPress={submit} isLoading={change.isPending} isDisabled={!rationale.trim()}>
              Tasdiqlash
            </Button>
          </div>
        )}
      >
        <div className={styles.form}>
          <p>
            {STATUS[detail.status].label} → <strong>{target ? STATUS[target].label : ''}</strong>
          </p>
          <TextArea
            label={decision ? 'Qaror asosi' : 'Sabab'}
            description={
              decision
                ? 'Qaror asosi tekshiruvga o‘zgarmas izoh sifatida yoziladi va hisobotga kiradi. Signal huquqiy xulosa emas: qaror dalillar va tekshirilgan muqobil izohlarga tayansin.'
                : 'Holat o‘zgarishi tarixda shu sabab bilan saqlanadi.'
            }
            value={rationale}
            onChange={setRationale}
            isRequired
            rows={5}
          />
          {change.isError && (
            <Notice tone="critical" title="Holat o‘zgarmadi">
              {problemMessage(change.error)}
            </Notice>
          )}
        </div>
      </Dialog>
    </>
  )
}
