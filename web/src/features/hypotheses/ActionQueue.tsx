/**
 * Region 7, the investigation action queue from the action engine: evidence requests derived from unmet prerequisites
 * and unresolved tests, ranked by how well they separate competing explanations, how much they matter and how
 * obtainable they are (a rank, never a probability). Authorized analysts record each step (requested, received,
 * reviewed), attach authorized records, re-run the affected evaluations and export the structured report. Every step is
 * kept in the request's history. The system never contacts enterprises or decides anything.
 */
import { useRef, useState } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, Checkbox, Dialog, Notice, Select, TextArea, TextField } from '../../design-system/components'
import { formatDate, formatDateTime, formatNumber } from '../../lib/format'
import { downloadFile } from '../shared/download'
import { reportPath, useAttachEvidence, useRecalculate, useReviewRequest } from './api'
import type { EvidenceRequest, HypothesisRunSummary, MarketEvent, RecommendedActions } from './contract.draft'
import { AVAILABILITY_UZ, NEXT_REVIEW, REVIEW_STATUS_UZ, type ReviewStatus } from './model'
import { QueryBlock, Region } from './parts'
import styles from './HypothesesPage.module.css'

const REVIEW_TONE: Record<ReviewStatus, 'neutral' | 'info' | 'warning' | 'success'> = {
  proposed: 'neutral',
  requested: 'info',
  received: 'info',
  under_review: 'warning',
  accepted: 'success',
  rejected: 'neutral',
  not_needed: 'neutral',
}

const SHA256 = /^[0-9a-f]{64}$/
const MAX_HYPOTHESES = 14

export function ActionQueue({
  caseId,
  event,
  run,
  q,
  canWrite,
  onSelectHypothesis,
}: {
  caseId: string
  event: MarketEvent
  run: HypothesisRunSummary | null
  q: { isPending: boolean; error: unknown; data: RecommendedActions | undefined; refetch: () => unknown }
  canWrite: boolean
  onSelectHypothesis: (id: string) => void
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
          {canWrite && <AttachRecordButton caseId={caseId} event={event} requests={q.data?.evidence_requests ?? []} />}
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
    </Region>
  )
}

function Queue({ caseId, actions, canWrite, onSelectHypothesis }: { caseId: string; actions: RecommendedActions; canWrite: boolean; onSelectHypothesis: (id: string) => void }) {
  const requests = [...actions.evidence_requests].sort((a, b) => a.priority_rank - b.priority_rank)
  return (
    <>
      <p className={styles.note}>{actions.note_uz}</p>
      {requests.length === 0 ? (
        <p className={styles.muted}>Ochiq dalil so‘rovi yo‘q.</p>
      ) : (
        <div className={styles.frame} role="region" aria-label="Dalil so‘rovlari" tabIndex={0}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col" className={styles.num}>
                  Navbat
                </th>
                <th scope="col">So‘raladigan dalil</th>
                <th scope="col">Gipotezalar</th>
                <th scope="col">Davr</th>
                <th scope="col">Mavjudligi</th>
                <th scope="col">Holat</th>
                {canWrite && <th scope="col">Amal</th>}
              </tr>
            </thead>
            <tbody>
              {requests.map((r) => (
                <RequestRow key={r.request_id} caseId={caseId} r={r} canWrite={canWrite} onSelectHypothesis={onSelectHypothesis} />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {actions.analytical_actions.length > 0 && (
        <>
          <h3 className={styles.subhead}>Analitik harakatlar</h3>
          <ul className={styles.plain}>
            {actions.analytical_actions.map((a) => (
              <li key={`${a.action_id}:${a.hypothesis_ids.join(',')}`} className={styles.text}>
                {a.label_uz} <span className={styles.muted}>· {a.hypothesis_ids.join(', ')} · {a.reason_uz}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  )
}

function RequestRow({ caseId, r, canWrite, onSelectHypothesis }: { caseId: string; r: EvidenceRequest; canWrite: boolean; onSelectHypothesis: (id: string) => void }) {
  const [historyOpen, setHistoryOpen] = useState(false)
  return (
    <tr>
      <td className={styles.num}>{formatNumber(r.priority_rank)}</td>
      <th scope="row">
        {r.requested_evidence_uz}
        <p className={styles.muted}>{r.reason_uz}</p>
        <p className={styles.muted}>
          Kutilgan foyda: {r.expected_value_uz} · navbat sababi: {r.priority_reason_uz}
        </p>
        {r.history.length > 0 && (
          <>
            <Button size="sm" variant="tertiary" onPress={() => setHistoryOpen((o) => !o)} aria-expanded={historyOpen}>
              Tarix ({formatNumber(r.history.length)})
            </Button>
            {historyOpen && (
              <ol className={styles.list}>
                {r.history.map((h, i) => (
                  <li key={`${h.at}:${i}`}>
                    {formatDateTime(h.at)} · {h.actor?.display_name ?? 'tizim'}: {h.from_status ? `${REVIEW_STATUS_UZ[h.from_status]} → ` : ''}
                    {REVIEW_STATUS_UZ[h.to_status]}
                    {h.note ? ` — ${h.note}` : ''}
                    {h.evidence_id ? ` (dalil ${h.evidence_id.slice(0, 8)})` : ''}
                  </li>
                ))}
              </ol>
            )}
          </>
        )}
      </th>
      <td>
        <span className={styles.inline}>
          {r.hypothesis_ids.map((h) => (
            <button key={h} type="button" className={styles.chip} onClick={() => onSelectHypothesis(h)}>
              {h}
            </button>
          ))}
        </span>
        {r.distinguishes.length > 0 && <p className={styles.muted}>ajratadi: {r.distinguishes.join(', ')}</p>}
      </td>
      <td>
        {formatDate(r.required_period.start)} – {formatDate(r.required_period.end)}
      </td>
      <td>{AVAILABILITY_UZ[r.current_availability]}</td>
      <td>
        <Badge size="sm" tone={REVIEW_TONE[r.review_status]}>
          {REVIEW_STATUS_UZ[r.review_status]}
        </Badge>
      </td>
      {canWrite && (
        <td>
          <ReviewButtons caseId={caseId} r={r} />
        </td>
      )}
    </tr>
  )
}

function ReviewButtons({ caseId, r }: { caseId: string; r: EvidenceRequest }) {
  const review = useReviewRequest(caseId)
  const [to, setTo] = useState<ReviewStatus | null>(null)
  const [note, setNote] = useState('')
  const [evidenceId, setEvidenceId] = useState('')
  const next = NEXT_REVIEW[r.review_status]
  if (next.length === 0) return <span className={styles.muted}>—</span>
  return (
    <>
      <span className={styles.actions}>
        {next.map((s) => (
          <Button key={s} size="sm" variant="secondary" onPress={() => setTo(s)}>
            {REVIEW_STATUS_UZ[s]}
          </Button>
        ))}
      </span>
      <Dialog
        title={to ? `So‘rov holati: ${REVIEW_STATUS_UZ[to]}` : ''}
        isOpen={to !== null}
        onOpenChange={(open) => {
          if (!open) {
            setTo(null)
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
                to &&
                review.mutate(
                  { request_id: r.request_id, to, note: note.trim() || null, evidence_id: to === 'received' ? evidenceId.trim() || null : null },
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
          <p className={styles.text}>{r.requested_evidence_uz}</p>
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
    </>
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

async function sha256Hex(file: File): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

/**
 * An authorized record (a document identified by its sha256, with its link) attached to the event's hypotheses. The
 * file is hashed in the browser and never uploaded here: the document itself goes to the case's attachments.
 */
function AttachRecordButton({ caseId, event, requests }: { caseId: string; event: MarketEvent; requests: readonly EvidenceRequest[] }) {
  const attach = useAttachEvidence(caseId)
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [name, setName] = useState('')
  const [sha, setSha] = useState('')
  const [url, setUrl] = useState('')
  const [note, setNote] = useState('')
  const [verified, setVerified] = useState(false)
  const [requestId, setRequestId] = useState<string>('')
  const [hashing, setHashing] = useState(false)
  const [hashError, setHashError] = useState<string | null>(null)
  const latestFile = useRef<File | null>(null)
  const request = requests.find((r) => r.request_id === requestId)
  const candidates = request ? request.hypothesis_ids : [...new Set(requests.flatMap((r) => r.hypothesis_ids))]
  // The contract takes at most 14 hypotheses per record; the dialog lists exactly the ones sent.
  const hypothesisIds = candidates.slice(0, MAX_HYPOTHESES)
  const valid = title.trim().length > 0 && name.trim().length > 0 && SHA256.test(sha) && hypothesisIds.length > 0 && !hashing
  const hashFile = (f: File) => {
    latestFile.current = f
    setName(f.name)
    setSha('')
    setHashError(null)
    setHashing(true)
    sha256Hex(f).then(
      (hex) => {
        if (latestFile.current === f) setSha(hex)
      },
      () => {
        if (latestFile.current === f) setHashError('Brauzer faylning sha256 qiymatini hisoblay olmadi; qiymatni qo‘lda kiriting.')
      },
    ).finally(() => {
      if (latestFile.current === f) setHashing(false)
    })
  }
  const reset = () => {
    setTitle('')
    setName('')
    setSha('')
    setUrl('')
    setNote('')
    setVerified(false)
    setRequestId('')
    setHashError(null)
    latestFile.current = null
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
          if (!o) attach.reset()
        }}
        isLocked={attach.isPending}
        size="lg"
        footer={(close) => (
          <div className={styles.actions}>
            <Button variant="secondary" onPress={close} isDisabled={attach.isPending}>
              Bekor qilish
            </Button>
            <Button
              variant="primary"
              isLoading={attach.isPending}
              isDisabled={!valid}
              onPress={() =>
                attach.mutate(
                  {
                    event_id: event.event_id,
                    title: title.trim(),
                    data_class: event.data_origin,
                    hypothesis_ids: hypothesisIds as [string, ...string[]],
                    request_id: request?.request_id ?? null,
                    document: { name: name.trim(), sha256: sha, url: url.trim() || null, retrieved_at: null },
                    records: [],
                    verified,
                    note: note.trim() || null,
                  },
                  {
                    onSuccess: () => {
                      reset()
                      close()
                    },
                  },
                )
              }
            >
              Biriktirish
            </Button>
          </div>
        )}
      >
        <div className={styles.form}>
          <p className={styles.note}>
            Yozuv avvalgi natijani o‘zgartirmaydi: u nomlangan gipotezalarning keyingi hisobiga kiradi. Fayl brauzerda sha256 bilan
            aniqlanadi va bu yerdan yuborilmaydi; hujjatning o‘zi tekshiruv ilovalariga biriktiriladi.
          </p>
          <Select
            label="So‘rovga javob (ixtiyoriy)"
            options={[{ id: '', label: '— so‘rovsiz —' }, ...requests.map((r) => ({ id: r.request_id, label: `${r.priority_rank}. ${r.requested_evidence_uz}` }))]}
            selectedKey={requestId}
            onSelectionChange={(k) => setRequestId(String(k ?? ''))}
          />
          <TextField label="Sarlavha" value={title} onChange={setTitle} isRequired />
          <label className={styles.text}>
            Hujjat fayli (sha256 brauzerda hisoblanadi){' '}
            <input
              type="file"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f) hashFile(f)
              }}
            />
          </label>
          <TextField label="Hujjat nomi" value={name} onChange={setName} isRequired />
          <TextField
            label="SHA-256"
            value={sha}
            onChange={(v) => setSha(v.trim().toLowerCase())}
            isRequired
            errorMessage={sha && !SHA256.test(sha) ? '64 ta o‘n oltilik belgi' : undefined}
            isInvalid={Boolean(sha) && !SHA256.test(sha)}
          />
          <TextField label="Manba havolasi (ixtiyoriy)" value={url} onChange={setUrl} />
          <TextArea label="Izoh" value={note} onChange={setNote} rows={2} />
          <Checkbox isSelected={verified} onChange={setVerified}>
            Yozuv manbasi bilan solishtirib tekshirildi (tekshirilmagan yozuv faqat kontekst sifatida olinadi)
          </Checkbox>
          {hashError && (
            <Notice tone="warning" title="Fayl aniqlanmadi">
              {hashError}
            </Notice>
          )}
          <p className={styles.muted}>Gipotezalar: {hypothesisIds.join(', ') || '—'}</p>
          {candidates.length > hypothesisIds.length && (
            <p className={styles.muted}>
              Bitta yozuv ko‘pi bilan {MAX_HYPOTHESES} ta gipotezaga biriktiriladi; qolgan {formatNumber(candidates.length - hypothesisIds.length)} tasi uchun
              aniq so‘rovni tanlang.
            </p>
          )}
          {attach.error && (
            <Notice tone="critical" title="Biriktirilmadi">
              {problemMessage(attach.error)}
            </Notice>
          )}
        </div>
      </Dialog>
    </>
  )
}
