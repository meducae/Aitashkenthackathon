/**
 * Region 3, the hypothesis matrix: one dense row per hypothesis with its two separate status dimensions, the evidence
 * for and against (shared evidence counted once), what is missing, the method and the next evidence request. Filters
 * by assessment and by evidence availability. No score and no probability: there is none to show.
 */
import { useMemo, useState } from 'react'
import { ChoiceChips, Notice, SegmentedControl, VisuallyHidden } from '../../design-system/components'
import { formatNumber } from '../../lib/format'
import type { EvidenceRequest, HypothesisMatrix, MatrixRow } from './contract.draft'
import { assessmentCounts, AVAILABILITY_UZ, filterRows, supportedTogether, type AssessmentFilter, type DataFilter } from './model'
import { Region, RetrospectiveLabel, StatusPair } from './parts'
import { EVIDENCE_ASSESSMENT, NO_ASSESSMENT } from './status'
import styles from './HypothesesPage.module.css'

const ASSESSMENT_CHIPS: { id: AssessmentFilter; label: string }[] = [
  { id: 'all', label: 'Hammasi' },
  { id: 'unresolved', label: 'Hal qilinmagan' },
  { id: 'SUPPORTING_EVIDENCE', label: EVIDENCE_ASSESSMENT.SUPPORTING_EVIDENCE.label },
  { id: 'CONSISTENT_WITH_AVAILABLE_DATA', label: EVIDENCE_ASSESSMENT.CONSISTENT_WITH_AVAILABLE_DATA.label },
  { id: 'MIXED_EVIDENCE', label: EVIDENCE_ASSESSMENT.MIXED_EVIDENCE.label },
  { id: 'CONTRADICTING_EVIDENCE', label: EVIDENCE_ASSESSMENT.CONTRADICTING_EVIDENCE.label },
  { id: 'INCONCLUSIVE', label: EVIDENCE_ASSESSMENT.INCONCLUSIVE.label },
  { id: 'no_assessment', label: NO_ASSESSMENT.label },
]

export function HypothesisMatrixRegion({
  matrix,
  requests,
  selectedId,
  onSelect,
}: {
  matrix: HypothesisMatrix
  requests: ReadonlyMap<string, EvidenceRequest>
  selectedId: string | null
  onSelect: (hypothesisId: string) => void
}) {
  const [assessment, setAssessment] = useState<AssessmentFilter>('all')
  const [data, setData] = useState<DataFilter>('all')
  const counts = useMemo(() => assessmentCounts(matrix.rows), [matrix.rows])
  const rows = useMemo(() => filterRows(matrix.rows, assessment, data), [matrix.rows, assessment, data])
  const together = supportedTogether(matrix)
  return (
    <Region id="gipotezalar" no={3} title="Gipotezalar matritsasi">
      <p className={styles.note}>{matrix.note_uz}</p>
      {matrix.run?.retrospective && <RetrospectiveLabel reasons={matrix.run.retrospective_reasons_uz} />}
      {together.length > 1 && (
        <Notice tone="info" title="Bir nechta tushuntirish bir vaqtda qo‘llab-quvvatlanadi">
          {together.join(', ')}: mavjud dalillar ularni bir-biridan ajratib bera olmaydi. Tizim bitta tushuntirishni majburlab
          tanlamaydi.
        </Notice>
      )}
      <div className={styles.filters}>
        <ChoiceChips
          label="Dalil bahosi"
          options={ASSESSMENT_CHIPS.filter((c) => c.id === 'all' || c.id === assessment || (counts[c.id] ?? 0) > 0).map((c) => ({ id: c.id, label: `${c.label} (${formatNumber(counts[c.id] ?? 0)})` }))}
          value={assessment}
          onChange={(v) => setAssessment(v as AssessmentFilter)}
        />
        <SegmentedControl<DataFilter>
          label="Ma’lumot"
          size="sm"
          options={[
            { id: 'all', label: 'Hammasi' },
            { id: 'complete', label: 'To‘liq' },
            { id: 'missing', label: 'Yetishmaydi' },
          ]}
          value={data}
          onChange={setData}
        />
      </div>
      <div className={styles.frame} role="region" aria-label="Gipotezalar jadvali" tabIndex={0}>
        <table className={styles.table}>
          <caption>
            <VisuallyHidden>
              Gipotezalar: {formatNumber(rows.length)} / {formatNumber(matrix.rows.length)}
            </VisuallyHidden>
          </caption>
          <thead>
            <tr>
              <th scope="col">Gipoteza</th>
              <th scope="col">Iqtisodiy mexanizm</th>
              <th scope="col">Baholash holati · dalil bahosi</th>
              <th scope="col" className={styles.num}>
                Qo‘llab-quvvatlovchi
              </th>
              <th scope="col" className={styles.num}>
                Zid
              </th>
              <th scope="col">Yetishmayotgan ma’lumot</th>
              <th scope="col">Metodika</th>
              <th scope="col">Keyingi qadam</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={8} className={styles.muted}>
                  Tanlangan filtrlarga mos gipoteza yo‘q.
                </td>
              </tr>
            )}
            {rows.map((r) => (
              <MatrixLine key={r.hypothesis_id} row={r} request={r.next_request_id ? requests.get(r.next_request_id) : undefined} selected={r.hypothesis_id === selectedId} onSelect={onSelect} />
            ))}
          </tbody>
        </table>
      </div>
    </Region>
  )
}

function MatrixLine({ row, request, selected, onSelect }: { row: MatrixRow; request: EvidenceRequest | undefined; selected: boolean; onSelect: (id: string) => void }) {
  const missing = row.missing_data.filter((m) => !m.met)
  const shared = new Set(row.shared_evidence_ids)
  const supportShared = row.supporting_evidence_ids.filter((id) => shared.has(id)).length
  return (
    <tr data-selected={selected || undefined} aria-current={selected || undefined}>
      <th scope="row">
        <button type="button" className={styles.rowButton} onClick={() => onSelect(row.hypothesis_id)} aria-label={`${row.hypothesis_id} ${row.title_uz}: batafsil`}>
          <span>
            {row.hypothesis_id} · {row.title_uz}
          </span>
          <span className={styles.muted}>v{row.hypothesis_version}</span>
        </button>
        {row.retrospective && <RetrospectiveLabel compact />}
      </th>
      <td>
        <span className={styles.clamp}>{row.mechanism_uz}</span>
      </td>
      <td>
        <StatusPair status={row.evaluation_status} assessment={row.evidence_assessment} />
        {row.gated_by.length > 0 && <p className={styles.muted}>{row.gated_by.join(', ')} natijasi to‘xtatdi</p>}
      </td>
      <td className={styles.num}>
        {formatNumber(row.supporting_evidence_ids.length)}
        {supportShared > 0 && <span className={styles.muted}> ({formatNumber(supportShared)} umumiy)</span>}
      </td>
      <td className={styles.num}>{formatNumber(row.contradicting_evidence_ids.length)}</td>
      <td>
        {missing.length === 0 ? (
          <span className={styles.muted}>—</span>
        ) : (
          <ul className={styles.plain}>
            {missing.slice(0, 2).map((m) => (
              <li key={m.requirement_id}>
                {m.label_uz} <span className={styles.muted}>· {AVAILABILITY_UZ[m.availability]}</span>
              </li>
            ))}
            {missing.length > 2 && <li className={styles.muted}>yana {formatNumber(missing.length - 2)} ta</li>}
          </ul>
        )}
      </td>
      <td>
        <code className={styles.code}>
          {row.method_id}@{row.method_version}
        </code>
      </td>
      <td>{request ? <span className={styles.clamp}>{request.requested_evidence_uz}</span> : <span className={styles.muted}>—</span>}</td>
    </tr>
  )
}
