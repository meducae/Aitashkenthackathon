/**
 * Region 7, the investigation action queue from the action engine: evidence requests derived from unmet prerequisites
 * and unresolved tests, ranked by how well they separate competing explanations, how much they matter and how
 * obtainable they are (a rank, never a probability). Authorized analysts record each step (requested, received,
 * reviewed), attach authorized records, re-run the affected evaluations and export the structured report. Every step is
 * kept in the request's history. The system never contacts enterprises or decides anything.
 */
import { useMemo, useState } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, Checkbox, Dialog, Notice, Select, TextArea, TextField } from '../../design-system/components'
import { formatDate, formatDateTime, formatNumber } from '../../lib/format'
import { downloadFile } from '../shared/download'
import { reportPath, useCreateRecord, useRecalculate, useRecords, useReviewRequest, useUploadAttachment, useWithdrawRecord, type CaseAttachment } from './api'
import type { AnalystEvidenceOut, EvidenceRequest, HypothesisRunSummary, MarketEvent, RecommendedActions } from './contract.draft'
import { actionProps, InvestigationActionBlock } from './blocks'
import { REVIEW_STATUS_UZ, type ReviewStatus } from './model'
import { QueryBlock, Region } from './parts'
import styles from './HypothesesPage.module.css'

const MAX_HYPOTHESES = 14

export function ActionQueue({
  caseId,
  event,
  run,
  q,
  canWrite,
  onSelectHypothesis,
  attachments,
}: {
  caseId: string
  event: MarketEvent
  run: HypothesisRunSummary | null
  q: { isPending: boolean; error: unknown; data: RecommendedActions | undefined; refetch: () => unknown }
  canWrite: boolean
  onSelectHypothesis: (id: string) => void
  /** The case's evidence; an analyst record references one of its attachments. */
  attachments: readonly CaseAttachment[]
}) {
  const [exportError, setExportError] = useState<unknown>(null)
  const [exporting, setExporting] = useState(false)
  if (!run) {
    return (
      <Region id="harakatlar" no={7} title="Tekshiruv harakatlari">
        <p className={styles.muted}>Gipotezalar baholangach, hal qilinmagan savollar uchun dalil so‘rovlari shu yerda paydo bo‘ladi.</p>
      </Region>
    )
  }
  const exportReport = async () => {
    setExporting(true)
    setExportError(null)
    try {
      await downloadFile(reportPath(caseId, run.run_id), `gipotezalar-${caseId.slice(0, 8)}-${run.run_id.slice(0, 8)}.json`)
    } catch (e) {
      setExportError(e)
    } finally {
      setExporting(false)
    }
  }
  return (
    <Region
      id="harakatlar"
      no={7}
      title="Tekshiruv harakatlari"
      actions={
        <>
          {canWrite && <RecalculateButton caseId={caseId} run={run} />}
          {canWrite && <AttachRecordButton caseId={caseId} event={event} requests={q.data?.evidence_requests ?? []} attachments={attachments} />}
          <Button size="sm" variant="secondary" iconStart="download" isLoading={exporting} onPress={() => void exportReport()}>
            Hisobot (JSON)
          </Button>
        </>
      }
    >
      {exportError != null && (
        <Notice tone="critical" title="Hisobot yuklab olinmadi">
          {problemMessage(exportError)}
        </Notice>
      )}
      {run.stale && (
        <Notice tone="warning" title="Natija eskirgan">
          {run.stale_reasons_uz.join(' ')} Ta’sirlangan gipotezalarni qayta hisoblang; avvalgi natija o‘zgarmaydi.
        </Notice>
      )}
      <QueryBlock q={q} label="Dalil so‘rovlari" height="10rem">
        {(actions) => <Queue caseId={caseId} actions={actions} canWrite={canWrite} onSelectHypothesis={onSelectHypothesis} />}
      </QueryBlock>
      <Records caseId={caseId} eventId={event.event_id} attachments={attachments} canWrite={canWrite} />
    </Region>
  )
}

function Queue({ caseId, actions, canWrite, onSelectHypothesis }: { caseId: string; actions: RecommendedActions; canWrite: boolean; onSelectHypothesis: (id: string) => void }) {
  const props = useMemo(() => actionProps(actions), [actions])
  const [pending, setPending] = useState<{ request: EvidenceRequest; to: ReviewStatus } | null>(null)
  return (
    <>
      <InvestigationActionBlock
        {...props}
        onSelectHypothesis={onSelectHypothesis}
        onReview={
          canWrite
            ? (id, to) => {
                const request = actions.evidence_requests.find((r) => r.request_id === id)
                if (request) setPending({ request, to })
              }
            : undefined
        }
      />
      <ReviewDialog caseId={caseId} pending={pending} onClose={() => setPending(null)} />
    </>
  )
}

/** Records one review transition of an evidence request, with a note and, when received, the attached evidence. */
function ReviewDialog({ caseId, pending, onClose }: { caseId: string; pending: { request: EvidenceRequest; to: ReviewStatus } | null; onClose: () => void }) {
  const review = useReviewRequest(caseId)
  const [note, setNote] = useState('')
  const [evidenceId, setEvidenceId] = useState('')
  const to = pending?.to ?? null
  return (
    <Dialog
      title={to ? `So‘rov holati: ${REVIEW_STATUS_UZ[to]}` : ''}
      isOpen={pending !== null}
      onOpenChange={(open) => {
        if (!open) {
          onClose()
          setNote('')
          setEvidenceId('')
          review.reset()
        }
      }}
      isLocked={review.isPending}
      size="md"
      footer={(close) => (
        <div className={styles.actions}>
          <Button variant="secondary" onPress={close} isDisabled={review.isPending}>
            Bekor qilish
          </Button>
          <Button
            variant="primary"
            isLoading={review.isPending}
            onPress={() =>
              pending &&
              review.mutate(
                { request_id: pending.request.request_id, to: pending.to, note: note.trim() || null, evidence_id: pending.to === 'received' ? evidenceId.trim() || null : null },
                {
                  onSuccess: () => {
                    setNote('')
                    setEvidenceId('')
                    close()
                  },
                },
              )
            }
          >
            Qayd etish
          </Button>
        </div>
      )}
    >
      <div className={styles.form}>
        <p className={styles.text}>{pending?.request.requested_evidence_uz}</p>
        <p className={styles.note}>Tizim korxonaga murojaat qilmaydi: bu qadam vakolatli xodim bajargan ishni qayd etadi va tarixda saqlanadi.</p>
        <TextArea label="Izoh" value={note} onChange={setNote} rows={3} />
        {to === 'received' && <TextField label="Biriktirilgan dalil identifikatori (ixtiyoriy)" value={evidenceId} onChange={setEvidenceId} />}
        {review.error && (
          <Notice tone="critical" title="Qayd etilmadi">
            {problemMessage(review.error)}
          </Notice>
        )}
      </div>
    </Dialog>
  )
}

function RecalculateButton({ caseId, run }: { caseId: string; run: HypothesisRunSummary }) {
  const recalc = useRecalculate(caseId)
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  return (
    <>
      <Button size="sm" variant="secondary" iconStart="history" onPress={() => setOpen(true)}>
        Qayta hisoblash
      </Button>
      <Dialog
        title="Ta’sirlangan gipotezalarni qayta hisoblash"
        isOpen={open}
        onOpenChange={(o) => {
          setOpen(o)
          if (!o) recalc.reset()
        }}
        isLocked={recalc.isPending}
        size="md"
        footer={(close) => (
          <div className={styles.actions}>
            <Button variant="secondary" onPress={close} isDisabled={recalc.isPending}>
              Bekor qilish
            </Button>
            <Button
              variant="primary"
              isLoading={recalc.isPending}
              isDisabled={!reason.trim()}
              onPress={() => recalc.mutate({ run_id: run.run_id, hypothesis_ids: [], reason: reason.trim() }, { onSuccess: () => { setReason(''); close() } })}
            >
              Qayta hisoblash
            </Button>
          </div>
        )}
      >
        <div className={styles.form}>
          <p className={styles.text}>
            Yangi ishga tushirish yaratiladi; {formatDate(run.created_at)} dagi natija va uning dalillari o‘zgarmaydi. Qaysi gipotezalar qayta
            hisoblanishini dvigatel qo‘shilgan yozuvlarga qarab aniqlaydi.
          </p>
          <TextArea label="Sabab" value={reason} onChange={setReason} rows={3} isRequired />
          {recalc.error && (
            <Notice tone="critical" title="Qayta hisoblanmadi">
              {problemMessage(recalc.error)}
            </Notice>
          )}
        </div>
      </Dialog>
    </>
  )
}

const RECORD_STATUS: Record<AnalystEvidenceOut['status'], { label: string; tone: 'neutral' | 'info' }> = {
  active: { label: 'Faol', tone: 'info' },
  superseded: { label: 'Almashtirilgan', tone: 'neutral' },
  withdrawn: { label: 'Qaytarib olingan', tone: 'neutral' },
}

/** The event's analyst records: what was attached, whether it was checked against its document, and its status. */
function Records({ caseId, eventId, attachments, canWrite }: { caseId: string; eventId: string; attachments: readonly CaseAttachment[]; canWrite: boolean }) {
  const q = useRecords(caseId)
  return (
    <>
      <h3 className={styles.subhead}>Tahlilchi yozuvlari</h3>
      <QueryBlock q={q} label="Tahlilchi yozuvlari" height="6rem">
        {(all) => {
          const records = all.filter((r) => r.event_id === eventId)
          if (records.length === 0) return <p className={styles.muted}>Bu hodisaga vakolatli yozuv biriktirilmagan.</p>
          const titles = new Map(attachments.map((a) => [a.id, a.title]))
          return (
            <div className={styles.frame} role="region" aria-label="Tahlilchi yozuvlari" tabIndex={0}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th scope="col">Yozuv</th>
                    <th scope="col">Gipotezalar</th>
                    <th scope="col">Tekshirilgan</th>
                    <th scope="col">Holat</th>
                    <th scope="col">Kim · qachon</th>
                    {canWrite && <th scope="col">Amal</th>}
                  </tr>
                </thead>
                <tbody>
                  {records.map((r) => (
                    <tr key={r.record_id}>
                      <th scope="row">
                        {r.title}
                        {r.attachment_evidence_id && <p className={styles.muted}>Hujjat: {titles.get(r.attachment_evidence_id) ?? r.attachment_evidence_id.slice(0, 8)}</p>}
                        {r.note && <p className={styles.muted}>{r.note}</p>}
                        {r.withdrawn_reason && <p className={styles.muted}>Qaytarib olish sababi: {r.withdrawn_reason}</p>}
                      </th>
                      <td>{r.hypothesis_ids.join(', ')}</td>
                      <td>
                        {r.verified
                          ? `Ha${r.verified_by ? `, ${r.verified_by.display_name}` : ''}`
                          : 'Yo‘q — faqat kontekst, bahoni o‘zgartirmaydi'}
                      </td>
                      <td>
                        <Badge size="sm" tone={RECORD_STATUS[r.status].tone}>
                          {RECORD_STATUS[r.status].label}
                        </Badge>
                      </td>
                      <td>
                        {r.created_by.display_name} · {formatDateTime(r.created_at)}
                      </td>
                      {canWrite && <td>{r.status === 'active' ? <WithdrawButton caseId={caseId} record={r} /> : <span className={styles.muted}>—</span>}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        }}
      </QueryBlock>
    </>
  )
}

function WithdrawButton({ caseId, record }: { caseId: string; record: AnalystEvidenceOut }) {
  const withdraw = useWithdrawRecord(caseId)
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  return (
    <>
      <Button size="sm" variant="secondary" onPress={() => setOpen(true)}>
        Qaytarib olish
      </Button>
      <Dialog
        title="Yozuvni qaytarib olish"
        isOpen={open}
        onOpenChange={(o) => {
          setOpen(o)
          if (!o) withdraw.reset()
        }}
        isLocked={withdraw.isPending}
        size="md"
        footer={(close) => (
          <div className={styles.actions}>
            <Button variant="secondary" onPress={close} isDisabled={withdraw.isPending}>
              Bekor qilish
            </Button>
            <Button
              variant="primary"
              isLoading={withdraw.isPending}
              isDisabled={!reason.trim()}
              onPress={() =>
                withdraw.mutate(
                  { record_id: record.record_id, reason: reason.trim() },
                  {
                    onSuccess: () => {
                      setReason('')
                      close()
                    },
                  },
                )
              }
            >
              Qaytarib olish
            </Button>
          </div>
        )}
      >
        <div className={styles.form}>
          <p className={styles.text}>
            «{record.title}» keyingi hisoblarga kirmaydi. Avvalgi natijalar va yozuvning o‘zi tarixda saqlanadi.
          </p>
          <TextArea label="Sabab" value={reason} onChange={setReason} rows={3} isRequired />
          {withdraw.error && (
            <Notice tone="critical" title="Qaytarib olinmadi">
              {problemMessage(withdraw.error)}
            </Notice>
          )}
        </div>
      </Dialog>
    </>
  )
}

const NEW_FILE = '__new'

/**
 * An authorized record attached to the event's hypotheses. Its document is case evidence: an attachment the case
 * already holds, or a file uploaded here to the case (the server computes its sha256). The record enters the next run
 * of the hypotheses it names and never changes an earlier one.
 */
function AttachRecordButton({
  caseId,
  event,
  requests,
  attachments,
}: {
  caseId: string
  event: MarketEvent
  requests: readonly EvidenceRequest[]
  attachments: readonly CaseAttachment[]
}) {
  const upload = useUploadAttachment(caseId)
  const create = useCreateRecord(caseId)
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [documentId, setDocumentId] = useState<string>(attachments[0]?.id ?? NEW_FILE)
  const [file, setFile] = useState<File | null>(null)
  const [note, setNote] = useState('')
  const [verified, setVerified] = useState(false)
  const [requestId, setRequestId] = useState<string>('')
  const request = requests.find((r) => r.request_id === requestId)
  const candidates = request ? request.hypothesis_ids : [...new Set(requests.flatMap((r) => r.hypothesis_ids))]
  // The contract takes at most 14 hypotheses per record; the dialog lists exactly the ones sent.
  const hypothesisIds = candidates.slice(0, MAX_HYPOTHESES)
  const pending = upload.isPending || create.isPending
  const hasDocument = documentId === NEW_FILE ? file !== null : documentId !== ''
  const valid = title.trim().length >= 3 && hasDocument && hypothesisIds.length > 0
  const reset = () => {
    setTitle('')
    setFile(null)
    setNote('')
    setVerified(false)
    setRequestId('')
    upload.reset()
    create.reset()
  }
  const submit = async (close: () => void) => {
    try {
      const attachmentId =
        documentId === NEW_FILE && file ? (await upload.mutateAsync({ file, title: title.trim(), data_class: event.data_origin })).id : documentId
      await create.mutateAsync({
        event_id: event.event_id,
        title: title.trim(),
        data_class: event.data_origin,
        hypothesis_ids: hypothesisIds as [string, ...string[]],
        request_id: request?.request_id ?? null,
        attachment_evidence_id: attachmentId,
        records: [],
        verified,
        note: note.trim() || null,
      })
      reset()
      close()
    } catch {
      // Shown from the mutation's error below; an uploaded file stays in the case's attachments.
    }
  }
  return (
    <>
      <Button size="sm" variant="secondary" iconStart="document" onPress={() => setOpen(true)}>
        Dalil biriktirish
      </Button>
      <Dialog
        title="Vakolatli yozuvni biriktirish"
        isOpen={open}
        onOpenChange={(o) => {
          setOpen(o)
          if (!o) reset()
        }}
        isLocked={pending}
        size="lg"
        footer={(close) => (
          <div className={styles.actions}>
            <Button variant="secondary" onPress={close} isDisabled={pending}>
              Bekor qilish
            </Button>
            <Button variant="primary" isLoading={pending} isDisabled={!valid} onPress={() => void submit(close)}>
              Biriktirish
            </Button>
          </div>
        )}
      >
        <div className={styles.form}>
          <p className={styles.note}>
            Yozuv avvalgi natijani o‘zgartirmaydi: u nomlangan gipotezalarning keyingi hisobiga kiradi. Hujjat tekshiruv ilovasi sifatida saqlanadi;
            uning sha256 qiymatini server hisoblaydi.
          </p>
          <Select
            label="So‘rovga javob (ixtiyoriy)"
            options={[{ id: '', label: '— so‘rovsiz —' }, ...requests.map((r) => ({ id: r.request_id, label: `${r.priority_rank}. ${r.requested_evidence_uz}` }))]}
            selectedKey={requestId}
            onSelectionChange={(k) => setRequestId(String(k ?? ''))}
          />
          <TextField label="Sarlavha" value={title} onChange={setTitle} isRequired />
          <Select
            label="Hujjat"
            options={[
              ...attachments.map((a) => ({ id: a.id, label: `${a.title} · sha256 ${a.content_sha256.slice(0, 12)}…` })),
              { id: NEW_FILE, label: 'Yangi fayl yuklash' },
            ]}
            selectedKey={documentId}
            onSelectionChange={(k) => setDocumentId(String(k ?? NEW_FILE))}
          />
          {documentId === NEW_FILE && (
            <label className={styles.text}>
              Fayl (tekshiruv ilovalariga yuklanadi){' '}
              <input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </label>
          )}
          <TextArea label="Izoh" value={note} onChange={setNote} rows={2} />
          <Checkbox isSelected={verified} onChange={setVerified}>
            Yozuv hujjat bilan solishtirib tekshirildi (tekshirilmagan yozuv faqat kontekst sifatida olinadi)
          </Checkbox>
          <p className={styles.muted}>Gipotezalar: {hypothesisIds.join(', ') || '—'}</p>
          {candidates.length > hypothesisIds.length && (
            <p className={styles.muted}>
              Bitta yozuv ko‘pi bilan {MAX_HYPOTHESES} ta gipotezaga biriktiriladi; qolgan {formatNumber(candidates.length - hypothesisIds.length)} tasi uchun
              aniq so‘rovni tanlang.
            </p>
          )}
          {upload.error && (
            <Notice tone="critical" title="Fayl yuklanmadi">
              {problemMessage(upload.error)}
            </Notice>
          )}
          {create.error && (
            <Notice tone="critical" title="Yozuv biriktirilmadi">
              {problemMessage(create.error)}
            </Notice>
          )}
        </div>
      </Dialog>
    </>
  )
}
