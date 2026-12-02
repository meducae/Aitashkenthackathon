/**
 * Integrity of one path's receipts (GET /fiscal/integrity/summary): receipts and lines per reliability state, and open
 * signals per rule. A signal is a reason for review, never a finding of wrongdoing.
 */
import { useState } from 'react'
import { DescriptionList, SegmentedControl, Section, Table, type TableColumn } from '../../design-system/components'
import { ResultLimitations } from '../shared/ResultLimitations'
import { formatNumber } from '../../lib/format'
import { useIntegrity, type AnalyticResult, type SourceId } from './api'
import { SEVERITY_LABEL, SIGNAL_CLASS_LABEL, SOURCE_OPTIONS, stateLook } from './model'
import { queryState } from './QueryState'
import styles from './FiscalPage.module.css'

type Row = unknown[]

function display(name: string, value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (name === 'state') return stateLook(String(value)).label
  if (name === 'signal_class') return SIGNAL_CLASS_LABEL[String(value)] ?? String(value)
  if (name === 'severity') return SEVERITY_LABEL[String(value)] ?? String(value)
  if (typeof value === 'boolean') return value ? 'ha' : 'yo‘q'
  if (typeof value === 'number') return formatNumber(value)
  return String(value)
}

function ResultTableView({ result, name }: { result: AnalyticResult; name: string }) {
  const table = result.tables?.find((t) => t.name === name)
  if (!table) return null
  const columns: TableColumn<Row>[] = table.columns.map((c, i) => ({
    id: c.name,
    header: c.label_uz,
    numeric: c.type === 'integer' || c.type === 'number',
    isRowHeader: i === 0,
    cell: (row) => display(c.name, row[i]),
  }))
  return (
    <Section level={3} title={table.title_uz}>
      <Table caption={table.title_uz} hideCaption columns={columns} rows={table.rows as Row[]} getRowId={(row) => String(row[0])} />
    </Section>
  )
}

export function IntegrityPanel() {
  const [source, setSource] = useState<SourceId>('soliq_receipt_check')
  const integrityQ = useIntegrity(source)
  const state = queryState(integrityQ, 'Yaxlitlik', 'fiscal.read')
  const result = integrityQ.data
  return (
    <div className={styles.stack}>
      <div className={styles.toolbar}>
        <SegmentedControl label="Manba" options={SOURCE_OPTIONS} value={source} onChange={setSource} />
      </div>
      {state ??
        (result && (
          <>
            <p className={styles.muted}>{result.method?.description_uz}</p>
            <DescriptionList
              items={(result.facts ?? []).map((f) => ({
                id: f.name,
                term: f.label_uz,
                description: typeof f.value === 'number' ? formatNumber(f.value) : String(f.value ?? '—'),
              }))}
            />
            <ResultTableView result={result} name="by_state" />
            <ResultTableView result={result} name="by_rule" />
            <ResultLimitations result={result} />
          </>
        ))}
    </div>
  )
}
