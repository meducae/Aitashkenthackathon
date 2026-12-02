/**
 * Region 4, the evidence inspector of one hypothesis evaluation, through the shared EvidenceInspectorBlock: why it has
 * its two statuses, every evidence item by its relationship with its original rows (/sources/lineage), evidence
 * shared with other hypotheses, what is missing, the tests on demand, and the analysts' review history. The
 * counterfactual laboratory opens from here as a separate drawer, labelled as simulation.
 */
import { useMemo, useState, type ReactNode } from 'react'
import { problemMessage } from '../../api/client'
import { Button, Notice, Select, TextArea } from '../../design-system/components'
import { formatDateTime } from '../../lib/format'
import { useEvaluation, useReviewEvaluation } from './api'
import { EvidenceInspectorBlock, inspectorProps } from './blocks'
import type { EvidenceGraph, HypothesisEvaluation, MatrixRow } from './contract.draft'
import { CounterfactualDrawer } from './CounterfactualLab'
import { QueryBlock, Region } from './parts'
import styles from './HypothesesPage.module.css'

const REVIEW_KIND_UZ: Record<string, string> = {
  note: 'Izoh',
  accepted_for_case: 'Tekshiruv uchun qabul qilindi',
  disputed: 'E’tiroz',
  needs_rerun: 'Qayta hisoblash kerak',
}

export function EvidenceInspector({
  caseId,
  evaluated,
  row,
  graph,
  canWrite,
  canSimulate,
  onSelectHypothesis,
}: {
  caseId: string
  /** Whether the event has a run: before it there is nothing to inspect. */
  evaluated: boolean
  /** The selected matrix row; null until a hypothesis is chosen. */
  row: MatrixRow | null
  graph: EvidenceGraph | undefined
  canWrite: boolean
  canSimulate: boolean
  onSelectHypothesis: (id: string) => void
}) {
  const q = useEvaluation(row?.evaluation_id ?? null)
  return (
    <Region id="dalillar" no={4} title="Dalillar inspektori">
      {!evaluated ? (
        <p className={styles.muted}>Gipotezalar baholangach, har birining dalillari shu yerda ochiladi.</p>
      ) : !row ? (
        <p className={styles.muted}>Matritsadan gipotezani tanlang: dalillari, testlari va manba qatorlari shu yerda ochiladi.</p>
      ) : (
        <QueryBlock q={q} label="Baholash" height="16rem">
          {(ev) => (
            <Inspection
              ev={ev}
              graph={graph}
              onSelectHypothesis={onSelectHypothesis}
              footer={
                <>
                  <CounterfactualDrawer row={row} canRun={canSimulate} />
                  <Reviews key={ev.evaluation_id} caseId={caseId} ev={ev} canWrite={canWrite} />
                </>
              }
            />
          )}
        </QueryBlock>
      )}
    </Region>
  )
}

function Inspection({ ev, graph, onSelectHypothesis, footer }: { ev: HypothesisEvaluation; graph: EvidenceGraph | undefined; onSelectHypothesis: (id: string) => void; footer: ReactNode }) {
  const view = useMemo(() => inspectorProps(ev, graph), [ev, graph])
  return <EvidenceInspectorBlock evaluation={view} onSelectHypothesis={onSelectHypothesis} footer={footer} />
}

function Reviews({ caseId, ev, canWrite }: { caseId: string; ev: HypothesisEvaluation; canWrite: boolean }) {
  const review = useReviewEvaluation(caseId)
  const [kind, setKind] = useState<'note' | 'accepted_for_case' | 'disputed' | 'needs_rerun'>('note')
  const [note, setNote] = useState('')
  return (
    <>
      <h4 className={styles.subhead}>Tahlilchi izohlari va qarorlari</h4>
      <p className={styles.note}>Izoh yoki qaror baholash holatini o‘zgartirmaydi; u tarixda saqlanadi.</p>
      {(ev.reviews ?? []).length === 0 ? (
        <p className={styles.muted}>Hali izoh yo‘q.</p>
      ) : (
        <ol className={styles.plain}>
          {(ev.reviews ?? []).map((r) => (
            <li key={r.id} className={styles.text}>
              <strong>{REVIEW_KIND_UZ[r.kind] ?? r.kind}</strong> · {r.created_by.display_name} · {formatDateTime(r.created_at)}
              <br />
              {r.note}
            </li>
          ))}
        </ol>
      )}
      {canWrite && (
        <form
          className={styles.form}
          onSubmit={(e) => {
            e.preventDefault()
            if (!note.trim()) return
            review.mutate({ evaluation_id: ev.evaluation_id, kind, note: note.trim() }, { onSuccess: () => setNote('') })
          }}
        >
          <Select
            label="Yozuv turi"
            options={Object.entries(REVIEW_KIND_UZ).map(([id, label]) => ({ id, label }))}
            selectedKey={kind}
            onSelectionChange={(k) => setKind(String(k) as typeof kind)}
          />
          <TextArea label="Matn" value={note} onChange={setNote} rows={3} isRequired />
          {review.error && (
            <Notice tone="critical" title="Saqlanmadi">
              {problemMessage(review.error)}
            </Notice>
          )}
          <div className={styles.actions}>
            <Button type="submit" size="sm" variant="secondary" isLoading={review.isPending} isDisabled={!note.trim()}>
              Saqlash
            </Button>
          </div>
        </form>
      )}
    </>
  )
}
