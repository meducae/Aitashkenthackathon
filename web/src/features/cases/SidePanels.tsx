/** Members, reports and the event history of a case. */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, IconButton, Link, Notice, Select, Skeleton, Timeline } from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import {
  reportDownloadUrl,
  useAddMember,
  useAssignableUsers,
  useCaseEvents,
  useCaseReports,
  useRemoveMember,
  useRequestReport,
} from './api'
import { EVENT_LABEL, STATUS, type CaseStatus } from './model'
import styles from './CasePage.module.css'
import type { CaseDetail, MemberOut } from './types'

type MemberRole = MemberOut['role']
const ROLE_LABEL: Record<MemberRole, string> = {
  lead: 'Mas’ul',
  analyst: 'Tahlilchi',
  reviewer: 'Nazoratchi',
  observer: 'Kuzatuvchi',
}
const ROLES = Object.keys(ROLE_LABEL) as MemberRole[]

export function MembersPanel({ detail }: { detail: CaseDetail }) {
  const canAssign = detail.permissions.includes('assign')
  const users = useAssignableUsers(canAssign)
  const add = useAddMember(detail.id)
  const remove = useRemoveMember(detail.id)
  const [userId, setUserId] = useState<string | null>(null)
  const [role, setRole] = useState<MemberRole>('analyst')
  const memberIds = new Set(detail.members.map((m) => m.user.id))
  const candidates = (users.data ?? []).filter((u) => !memberIds.has(u.id) || role === 'lead')
  const error = add.error ?? remove.error

  return (
    <div className={styles.stack}>
      <ul className={styles.members}>
        {detail.members.map((m) => (
          <li key={m.user.id} className={styles.member}>
            <span>
              {m.user.display_name} <span className={styles.muted}>@{m.user.username}</span>
            </span>
            <Badge size="sm" tone={m.role === 'lead' ? 'primary' : 'neutral'}>
              {ROLE_LABEL[m.role]}
            </Badge>
            {canAssign && m.role !== 'lead' && (
              <IconButton
                icon="close"
                label={`${m.user.display_name}ni olib tashlash`}
                size="sm"
                variant="tertiary"
                onPress={() => remove.mutate(m.user.id)}
                isDisabled={remove.isPending}
              />
            )}
          </li>
        ))}
      </ul>
      {canAssign && (
        <div className={styles.form}>
          {users.isPending ? (
            <Skeleton shape="block" height="3rem" />
          ) : (
            <div className={styles.formRow}>
              <Select
                label="Foydalanuvchi"
                placeholder="Tanlang"
                options={candidates.map((u) => ({ id: u.id, label: `${u.display_name} (@${u.username})` }))}
                selectedKey={userId}
                onSelectionChange={(k) => setUserId(k === null ? null : String(k))}
              />
              <Select
                label="Vazifa"
                options={ROLES.map((r) => ({ id: r, label: ROLE_LABEL[r] }))}
                selectedKey={role}
                onSelectionChange={(k) => setRole(k as MemberRole)}
              />
            </div>
          )}
          <Button
            size="sm"
            variant="secondary"
            iconStart="user"
            isDisabled={!userId}
            isLoading={add.isPending}
            onPress={() => userId && add.mutate({ user_id: userId, role }, { onSuccess: () => setUserId(null) })}
          >
            {role === 'lead' ? 'Mas’ul qilib tayinlash' : 'A’zo qo‘shish'}
          </Button>
          {role === 'lead' && (
            <p className={styles.muted}>Tekshiruvda bitta mas’ul bo‘ladi: avvalgi mas’ul tahlilchi bo‘lib qoladi.</p>
          )}
        </div>
      )}
      {error && (
        <Notice tone="critical" title="A’zolar o‘zgarmadi">
          {problemMessage(error)}
        </Notice>
      )}
    </div>
  )
}

export function ReportsPanel({ detail }: { detail: CaseDetail }) {
  const [awaiting, setAwaiting] = useState<number | null>(null)
  const reports = useCaseReports(detail.id, awaiting !== null)
  const request = useRequestReport(detail.id)
  const count = reports.data?.length ?? 0
  if (awaiting !== null && count > awaiting) setAwaiting(null)
  const canExport = detail.permissions.includes('export')

  return (
    <div className={styles.stack}>
      {canExport && (
        <Button
          size="sm"
          variant="secondary"
          iconStart="document"
          isLoading={request.isPending || awaiting !== null}
          onPress={() => request.mutate(undefined, { onSuccess: () => setAwaiting(count) })}
        >
          HTML hisobot tuzish
        </Button>
      )}
      {request.isError && (
        <Notice tone="critical" title="Hisobot so‘ralmadi">
          {problemMessage(request.error)}
        </Notice>
      )}
      {reports.isPending ? (
        <Skeleton shape="block" height="4rem" />
      ) : reports.isError ? (
        <p className={styles.muted}>{problemMessage(reports.error)}</p>
      ) : count === 0 ? (
        <p className={styles.muted}>
          Hisobot hali tuzilmagan. Hisobot joriy snapshot bo‘yicha dalillar, manbalar, ma’lumot sinflari va cheklovlar
          bilan tuziladi.
        </p>
      ) : (
        <ul className={styles.reports}>
          {(reports.data ?? []).map((r) => (
            <li key={r.id} className={styles.report}>
              <span>
                {formatDateTime(r.generated_at)} · {r.generated_by.display_name} · {formatNumber(r.bytes / 1024, 0)} KB
              </span>
              <span className={styles.badges}>
                {r.data_classes.map((c) => (
                  <DataClassBadge key={c} value={c} size="sm" />
                ))}
              </span>
              {canExport && (
                <Link href={reportDownloadUrl(r.id)} variant="standalone">
                  Yuklab olish
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

const FIELD_LABEL: Record<string, string> = { title: 'nomi', summary: 'tavsifi', priority: 'ustuvorligi' }

function eventDetail(type: string, data: Record<string, unknown>): string | null {
  if (type === 'status_changed') {
    const from = STATUS[data.from as CaseStatus]?.label ?? String(data.from ?? '')
    const to = STATUS[data.to as CaseStatus]?.label ?? String(data.to ?? '')
    return `${from} → ${to}`
  }
  if (type === 'updated') return `O‘zgargan: ${Object.keys(data).map((k) => FIELD_LABEL[k] ?? k).join(', ')}`
  if (type === 'created' && typeof data.title === 'string') return data.title
  if ((type === 'evidence_added' || type === 'signal_linked') && typeof data.title === 'string') return data.title
  return null
}

export function HistoryPanel({ caseId }: { caseId: string }) {
  const events = useCaseEvents(caseId)
  if (events.isPending) return <Skeleton shape="block" height="8rem" />
  if (events.isError) return <p className={styles.muted}>{problemMessage(events.error)}</p>
  const items = [...(events.data ?? [])].reverse().map((e) => ({
    id: String(e.id),
    status: 'done' as const,
    title: EVENT_LABEL[e.type] ?? e.type,
    time: formatDateTime(e.at),
    description: eventDetail(e.type, e.data) ?? undefined,
    meta: e.actor?.display_name ?? 'tizim',
  }))
  return <Timeline label="Tekshiruv tarixi" items={items} />
}
