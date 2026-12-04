/**
 * Case notes. Notes are never edited or deleted: a correction is a new note that supersedes the earlier one, whose text
 * stays visible, struck through. Decision notes are written only by a status change.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import { Badge, Button, Notice, Select, TextArea, TextField } from '../../design-system/components'
import { cx } from '../../design-system/cx'
import { formatDateTime } from '../../lib/format'
import { useAddNote } from './api'
import { CLOSED_STATUSES, FACTOR_STATUS, NOTE_KIND, noteChain, type NoteKind } from './model'
import styles from './CasePage.module.css'
import type { CaseDetail, NoteOut } from './types'

type FactorStatus = NonNullable<NoteOut['factor_status']>
const FACTOR_STATUSES = Object.keys(FACTOR_STATUS) as FactorStatus[]

function NoteForm({ detail, correcting, onDone }: { detail: CaseDetail; correcting: NoteOut | null; onDone: () => void }) {
  const canReview = detail.permissions.includes('decide')
  const canEdit = detail.permissions.includes('edit')
  const add = useAddNote(detail.id)
  const [kind, setKind] = useState<NoteKind>(correcting?.kind ?? (canEdit ? 'note' : 'review_comment'))
  const [body, setBody] = useState(correcting?.body ?? '')
  const [factor, setFactor] = useState(correcting?.factor ?? '')
  const [factorStatus, setFactorStatus] = useState<FactorStatus>(correcting?.factor_status ?? 'tested')
  const alternative = kind === 'alternative_explanation'
  // a supervisor outside the case may write only the review comment (review R2)
  const kinds: NoteKind[] = [
    ...(canEdit ? (['note', 'alternative_explanation'] as const) : []),
    ...(canReview ? (['review_comment'] as const) : []),
  ]
  const valid = body.trim().length > 0 && (!alternative || factor.trim().length > 0)

  const submit = () => {
    if (!valid) return
    add.mutate(
      {
        kind,
        body: body.trim(),
        supersedes_id: correcting?.id ?? null,
        factor: alternative ? factor.trim() : null,
        factor_status: alternative ? factorStatus : null,
      },
      {
        onSuccess: () => {
          setBody('')
          setFactor('')
          onDone()
        },
      },
    )
  }

  return (
    <div className={styles.form}>
      {correcting ? (
        <Notice tone="info" live="off" title="Tuzatish">
          Yangi izoh {formatDateTime(correcting.created_at)} dagi izohning o‘rnini bosadi; avvalgi matn tarixda qoladi.
        </Notice>
      ) : (
        <Select
          label="Izoh turi"
          name="note_kind"
          options={kinds.map((k) => ({ id: k, label: NOTE_KIND[k] }))}
          selectedKey={kind}
          onSelectionChange={(k) => setKind(k as NoteKind)}
        />
      )}
      {alternative && (
        <div className={styles.formRow}>
          <TextField
            label="Omil"
            name="factor"
            description="Masalan: valyuta kursi, mavsumiylik, xomashyo narxi, tarif."
            value={factor}
            onChange={setFactor}
            maxLength={80}
            isRequired
          />
          <Select
            label="Tekshiruv holati"
            name="factor_status"
            options={FACTOR_STATUSES.map((s) => ({ id: s, label: FACTOR_STATUS[s] }))}
            selectedKey={factorStatus}
            onSelectionChange={(k) => setFactorStatus(k as FactorStatus)}
          />
        </div>
      )}
      <TextArea label="Matn" name="body" value={body} onChange={setBody} isRequired rows={4} />
      {add.isError && (
        <Notice tone="critical" title="Izoh saqlanmadi">
          {problemMessage(add.error)}
        </Notice>
      )}
      <div className={styles.footer}>
        {correcting && (
          <Button variant="tertiary" size="sm" onPress={onDone} isDisabled={add.isPending}>
            Bekor qilish
          </Button>
        )}
        <Button variant="primary" size="sm" onPress={submit} isLoading={add.isPending} isDisabled={!valid}>
          {correcting ? 'Tuzatishni saqlash' : 'Izoh qo‘shish'}
        </Button>
      </div>
    </div>
  )
}

export function NotesPanel({ detail }: { detail: CaseDetail }) {
  const { user } = useAuth()
  const [correcting, setCorrecting] = useState<NoteOut | null>(null)
  const canEdit = detail.permissions.includes('edit')
  const canReview = detail.permissions.includes('decide') && !CLOSED_STATUSES.has(detail.status)
  const canWrite = (note: NoteOut) => (note.kind === 'review_comment' ? canReview : canEdit)
  const isLead = detail.lead?.id === user?.id
  const chain = noteChain(detail.notes)

  return (
    <div className={styles.stack}>
      {chain.length === 0 ? (
        <p className={styles.muted}>Hali izoh yo‘q.</p>
      ) : (
        <ol className={styles.notes}>
          {chain.map(({ note, supersededBy }) => (
            <li key={note.id} className={cx(styles.note, supersededBy && styles.superseded)}>
              <div className={styles.noteHead}>
                <Badge size="sm" tone={note.kind === 'decision_rationale' ? 'primary' : 'neutral'}>
                  {NOTE_KIND[note.kind]}
                </Badge>
                <span className={styles.muted}>
                  {note.created_by.display_name} · {formatDateTime(note.created_at)}
                </span>
                {supersededBy && <span className={styles.muted}>tuzatilgan</span>}
              </div>
              {note.factor && (
                <p className={styles.factor}>
                  Omil: <strong>{note.factor}</strong>
                  {note.factor_status ? ` — ${FACTOR_STATUS[note.factor_status]}` : ''}
                </p>
              )}
              <p className={styles.noteBody}>{supersededBy ? <s>{note.body}</s> : note.body}</p>
              {canWrite(note) &&
                !supersededBy &&
                note.kind !== 'decision_rationale' &&
                (note.created_by.id === user?.id || isLead) &&
                correcting?.id !== note.id && (
                  <Button variant="tertiary" size="sm" iconStart="edit" onPress={() => setCorrecting(note)}>
                    Tuzatish
                  </Button>
                )}
            </li>
          ))}
        </ol>
      )}
      {(canEdit || canReview) && (
        <NoteForm key={correcting?.id ?? 'new'} detail={detail} correcting={correcting} onDone={() => setCorrecting(null)} />
      )}
    </div>
  )
}
