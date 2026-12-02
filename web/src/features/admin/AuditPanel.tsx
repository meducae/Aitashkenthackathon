/**
 * Audit log (admin.audit): the append-only event chain, newest first, filtered on the server, and the chain check
 * that recomputes every hash from the first event. Its answer is shown as the server gives it: intact with the count
 * checked, or broken at a named event.
 */
import { parseDate, type CalendarDate } from '@internationalized/date'
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, DateField, Notice, Pagination, Section, Select, Table, TextField, type TableColumn } from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { AUDIT_PAGE, useAudit, useAuditVerify, type AuditEvent } from './api'
import { auditQuery, detailLines, EMPTY_AUDIT_FORM, look, OUTCOME, OUTCOME_OPTIONS, type AuditForm } from './model'
import { queryState } from './QueryState'
import styles from './Admin.module.css'

const toCalendar = (value: string): CalendarDate | null => (value ? parseDate(value) : null)

const COLUMNS: TableColumn<AuditEvent>[] = [
  { id: 'id', header: '№', numeric: true, cell: (e) => formatNumber(e.id) },
  { id: 'at', header: 'Vaqt', cell: (e) => formatDateTime(e.at) },
  {
    id: 'actor',
    header: 'Bajaruvchi',
    // An event can carry the actor's id without the name (account creation does); with neither the server names nobody.
    cell: (e) =>
      e.actor_username ? (
        <code className={styles.token}>{e.actor_username}</code>
      ) : e.actor_id ? (
        <span className={styles.cellStack}>
          <code>{e.actor_id}</code>
          <span className={styles.muted}>nomi yozilmagan</span>
        </span>
      ) : (
        <span className={styles.muted}>—</span>
      ),
  },
  { id: 'action', header: 'Amal', isRowHeader: true, cell: (e) => <code className={styles.token}>{e.action}</code> },
  {
    id: 'resource',
    header: 'Obyekt',
    cell: (e) =>
      e.resource_type ? (
        <span className={styles.cellStack}>
          <span>{e.resource_type}</span>
          {e.resource_id && <code>{e.resource_id}</code>}
        </span>
      ) : (
        '—'
      ),
  },
  {
    id: 'outcome',
    header: 'Natija',
    cell: (e) => {
      const l = look(OUTCOME, e.outcome)
      return (
        <Badge tone={l.tone} icon={l.icon} size="sm">
          {l.label}
        </Badge>
      )
    },
  },
  {
    id: 'details',
    header: 'Tafsilotlar',
    cell: (e) => {
      const lines = detailLines(e.details)
      return (
        <span className={styles.cellStack}>
          {lines.length ? lines.map((l) => <span key={l} className={styles.detail}>{l}</span>) : '—'}
          {(e.ip || e.request_id) && (
            <span className={styles.muted}>
              {[e.ip, e.request_id && `so‘rov ${e.request_id.slice(0, 8)}`].filter(Boolean).join(' · ')}
            </span>
          )}
        </span>
      )
    },
  },
]

function ChainCheck() {
  const verify = useAuditVerify()
  const [checkedAt, setCheckedAt] = useState<Date | null>(null)
  const result = verify.data
  const run = () => verify.mutate(undefined, { onSuccess: () => setCheckedAt(new Date()) })
  // The check covers the chain as it was then; events written later are not part of the answer.
  const when = checkedAt ? ` Tekshiruv vaqti: ${formatDateTime(checkedAt)}; undan keyingi yozuvlar kirmagan.` : ''
  return (
    <Section
      title="Zanjir yaxlitligi"
      level={3}
      description="Har bir yozuv oldingisining xeshi bilan bog‘langan. Tekshiruv birinchi yozuvdan boshlab barcha xeshlarni qayta hisoblaydi."
      actions={
        <Button variant="secondary" isLoading={verify.isPending} onPress={run}>
          Zanjirni tekshirish
        </Button>
      }
    >
      {verify.isError && (
        <Notice tone="critical" live="auto" title="Tekshiruv bajarilmadi">
          {problemMessage(verify.error)}
        </Notice>
      )}
      {result?.ok === true && (
        <Notice tone="success" live="auto" title="Zanjir butun">
          {formatNumber(result.checked)} ta yozuv tekshirildi: barcha xeshlar va bog‘lanishlar mos.{when}
        </Notice>
      )}
      {result?.ok === false && (
        <Notice tone="critical" live="auto" title="Zanjir uzilgan">
          {typeof result.broken_at === 'number' ? `№ ${formatNumber(result.broken_at)} yozuvning xeshi yoki oldingi yozuvga bog‘lanishi mos emas. ` : ''}
          Undan oldingi {formatNumber(result.checked)} ta yozuv mos. Jurnal o‘zgartirilgan bo‘lishi mumkin: xavfsizlik mas’uliga xabar bering.{when}
        </Notice>
      )}
      {!result && !verify.isError && <p className={styles.muted}>Tekshiruv hali ishga tushirilmagan.</p>}
    </Section>
  )
}

export function AuditPanel() {
  const [form, setForm] = useState<AuditForm>(EMPTY_AUDIT_FORM)
  const [applied, setApplied] = useState<AuditForm>(EMPTY_AUDIT_FORM)
  const [offset, setOffset] = useState(0)
  const auditQ = useAudit(auditQuery(applied), offset)
  const state = queryState(auditQ, 'Audit jurnali', 'admin.audit')
  const update = (patch: Partial<AuditForm>) => setForm((f) => ({ ...f, ...patch }))
  const filtered = JSON.stringify(applied) !== JSON.stringify(EMPTY_AUDIT_FORM)

  return (
    <div className={styles.stack}>
      <ChainCheck />
      <Section title="Hodisalar" level={3}>
        <form
          className={styles.filters}
          aria-label="Audit jurnali filtrlari"
          onSubmit={(e) => {
            e.preventDefault()
            setOffset(0)
            setApplied(form)
          }}
        >
          <TextField label="Amal (boshlanishi)" description="Masalan: auth. yoki admin.users" value={form.action} onChange={(v) => update({ action: v })} />
          <TextField label="Bajaruvchi" description="Foydalanuvchi nomi" value={form.actor} onChange={(v) => update({ actor: v })} />
          <Select label="Natija" options={OUTCOME_OPTIONS} selectedKey={form.outcome} onSelectionChange={(k) => update({ outcome: String(k) })} />
          <DateField label="Sanadan" value={toCalendar(form.from)} onChange={(v) => update({ from: v ? v.toString() : '' })} />
          <DateField label="Sanagacha" value={toCalendar(form.to)} onChange={(v) => update({ to: v ? v.toString() : '' })} />
          <div className={styles.actions}>
            <Button type="submit" variant="primary">
              Qo‘llash
            </Button>
            {filtered && (
              <Button
                variant="tertiary"
                onPress={() => {
                  setForm(EMPTY_AUDIT_FORM)
                  setApplied(EMPTY_AUDIT_FORM)
                  setOffset(0)
                }}
              >
                Tozalash
              </Button>
            )}
          </div>
        </form>
        {state ?? (
          <>
            <p className={styles.muted}>
              {formatNumber(auditQ.data?.total ?? 0)} ta hodisa{filtered ? ' (filtr bo‘yicha)' : ''}; sanalar Toshkent vaqti bilan.
            </p>
            <Table
              caption="Audit hodisalari"
              hideCaption
              columns={COLUMNS}
              rows={auditQ.data?.items ?? []}
              getRowId={(e) => String(e.id)}
              className={auditQ.isPlaceholderData ? styles.stale : undefined}
              emptyMessage={filtered ? 'Filtrga mos hodisa yo‘q.' : 'Jurnal bo‘sh.'}
            />
            {auditQ.data && auditQ.data.total > AUDIT_PAGE && (
              <Pagination
                label="Audit jurnali sahifalari"
                hasPrevious={offset > 0}
                hasNext={offset + AUDIT_PAGE < auditQ.data.total}
                onPrevious={() => setOffset(Math.max(0, offset - AUDIT_PAGE))}
                onNext={() => setOffset(offset + AUDIT_PAGE)}
                loading={auditQ.isFetching ? 'next' : undefined}
                summary={`${formatNumber(offset + 1)}–${formatNumber(Math.min(offset + AUDIT_PAGE, auditQ.data.total))} / ${formatNumber(auditQ.data.total)}`}
              />
            )}
          </>
        )}
      </Section>
    </div>
  )
}
