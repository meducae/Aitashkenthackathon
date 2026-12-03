/**
 * The hypothesis matrix: one dense row per hypothesis with its two separate status dimensions, the evidence for and
 * against (shared evidence counted once), what is missing, the method and the next evidence request. Optional filters
 * by assessment and by evidence availability. No score and no probability: there is none to show.
 */
import { Fragment, useMemo, useState } from 'react'
import { ChoiceChips, Notice, SegmentedControl, VisuallyHidden } from '../../../design-system/components'
import { formatNumber } from '../../../lib/format'
import styles from '../HypothesesPage.module.css'
import { assessmentCounts, filterRows, supportedTogether, type AssessmentFilter, type DataFilter } from '../model'
import { RetrospectiveLabel, StatusPair } from '../parts'
import { EVIDENCE_ASSESSMENT, NO_ASSESSMENT } from '../status'
import { BlockHeading } from './BlockHeading'
import type { HeadingLevel, MatrixRowView } from './types'

export interface HypothesisMatrixBlockProps {
  rows: readonly MatrixRowView[]
  note?: string | null
  /** Non-null when the run is a retrospective reconstruction. */
  retrospectiveReasons?: readonly string[] | null
  selectedId?: string | null
  onSelect?: (id: string) => void
  /** Show the assessment and availability filters (default true). */
  filters?: boolean
  /** Compact drops the mechanism, method and next-step columns for a narrow host. */
  density?: 'regular' | 'compact'
  title?: string
  headingLevel?: HeadingLevel
}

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

export function HypothesisMatrixBlock({
  rows: all,
  note,
  retrospectiveReasons = null,
  selectedId = null,
  onSelect,
  filters = true,
  density = 'regular',
  title,
  headingLevel,
}: HypothesisMatrixBlockProps) {
  const [assessment, setAssessment] = useState<AssessmentFilter>('all')
  const [data, setData] = useState<DataFilter>('all')
  const counts = useMemo(() => assessmentCounts(all), [all])
  const rows = useMemo(() => (filters ? filterRows(all, assessment, data) : [...all]), [all, assessment, data, filters])
  const together = supportedTogether(all)
  const compact = density === 'compact'
  const cols = compact ? 5 : 8
  // The block-level notice already covers a run whose every row is retrospective; a row badge then repeats it.
  const rowRetro = !(retrospectiveReasons && all.every((r) => r.retrospective))
  return (
    <div className={styles.block}>
      {title && <BlockHeading level={headingLevel}>{title}</BlockHeading>}
      {note && <p className={styles.note}>{note}</p>}
      {retrospectiveReasons && <RetrospectiveLabel reasons={retrospectiveReasons} />}
      {together.length > 1 && (
        <Notice tone="info" title="Bir nechta tushuntirish bir vaqtda qo‘llab-quvvatlanadi">
          {together.join(', ')}: dalillar ularni ajratib bera olmaydi; tizim bittasini majburlab tanlamaydi.
        </Notice>
      )}
      {filters && (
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
      )}
      <div className={styles.frame} role="region" aria-label="Gipotezalar jadvali" tabIndex={0}>
        <table className={styles.table} data-density={density}>
          <caption>
            <VisuallyHidden>
              Gipotezalar: {formatNumber(rows.length)} / {formatNumber(all.length)}
            </VisuallyHidden>
          </caption>
          <thead>
            <tr>
              <th scope="col">Gipoteza</th>
              {!compact && <th scope="col">Iqtisodiy mexanizm</th>}
              <th scope="col">Baholash holati · dalil bahosi</th>
              <th scope="col" className={styles.num}>
                Qo‘llab-quvvatlovchi
              </th>
              <th scope="col" className={styles.num}>
                Zid
              </th>
              <th scope="col">Yetishmaydi</th>
              {!compact && <th scope="col">Metodika</th>}
              {!compact && <th scope="col">Keyingi qadam</th>}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={cols} className={styles.muted}>
                  Tanlangan filtrlarga mos gipoteza yo‘q.
                </td>
              </tr>
            )}
            {rows.map((r) => (
              <MatrixLine key={r.id} row={r} compact={compact} selected={r.id === selectedId} onSelect={onSelect} retroBadge={rowRetro} />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/**
 * A method id (name@version) that breaks only after the dots of its name, so the column keeps a readable width instead
 * of wrapping per letter; the version stays whole.
 */
function MethodId({ id }: { id: string }) {
  const at = id.indexOf('@')
  const name = at < 0 ? id : id.slice(0, at)
  const version = at < 0 ? '' : id.slice(at)
  return (
    <code className={`${styles.code} ${styles.methodId}`}>
      {name.split('.').map((part, i) => (
        <Fragment key={i}>
          {i > 0 && (
            <>
              .<wbr />
            </>
          )}
          {part}
        </Fragment>
      ))}
      {version}
    </code>
  )
}

function MatrixLine({
  row,
  compact,
  selected,
  onSelect,
  retroBadge,
}: {
  row: MatrixRowView
  compact: boolean
  selected: boolean
  onSelect?: (id: string) => void
  retroBadge: boolean
}) {
  const missing = row.missing.filter((m) => !m.met)
  const shared = new Set(row.shared)
  const supportShared = row.supporting.filter((id) => shared.has(id)).length
  const name = (
    <>
      <span>
        {row.id} · {row.title}
      </span>
      {row.version && <span className={styles.muted}>v{row.version}</span>}
    </>
  )
  return (
    <tr data-selected={selected || undefined} aria-current={selected || undefined}>
      <th scope="row">
        {onSelect ? (
          <button type="button" className={styles.rowButton} onClick={() => onSelect(row.id)} aria-label={`${row.id} ${row.title}: batafsil`}>
            {name}
          </button>
        ) : (
          <span className={styles.rowName}>{name}</span>
        )}
        {retroBadge && row.retrospective && <RetrospectiveLabel compact />}
      </th>
      {!compact && (
        <td>
          <span className={styles.clamp}>{row.mechanism}</span>
        </td>
      )}
      <td>
        <StatusPair status={row.status} assessment={row.assessment} />
        {(row.gatedBy ?? []).length > 0 && <p className={styles.muted}>{(row.gatedBy ?? []).join(', ')} natijasi to‘xtatdi</p>}
      </td>
      <td className={styles.num}>
        {formatNumber(row.supporting.length)}
        {supportShared > 0 && <span className={styles.muted}> ({formatNumber(supportShared)} umumiy)</span>}
      </td>
      <td className={styles.num}>{formatNumber(row.contradicting.length)}</td>
      <td className={compact ? undefined : styles.textCell}>
        {missing.length === 0 ? (
          <span className={styles.muted}>—</span>
        ) : compact ? (
          <details>
            <summary>{formatNumber(missing.length)} ta</summary>
            <ul className={styles.plain}>
              {missing.map((m) => (
                <li key={m.id}>{m.label}</li>
              ))}
            </ul>
          </details>
        ) : (
          <ul className={styles.plain}>
            {missing.slice(0, 2).map((m) => (
              <li key={m.id}>
                {m.label}
                {m.availability && <span className={styles.muted}> · {m.availability}</span>}
              </li>
            ))}
            {missing.length > 2 && <li className={styles.muted}>yana {formatNumber(missing.length - 2)} ta</li>}
          </ul>
        )}
      </td>
      {!compact && (
        <td>
          {row.method ? <MethodId id={row.method} /> : <code className={styles.code}>–</code>}
        </td>
      )}
      {!compact && (
        <td className={styles.textCell}>{row.nextStep ? <span className={styles.clamp}>{row.nextStep}</span> : <span className={styles.muted}>—</span>}</td>
      )}
    </tr>
  )
}
