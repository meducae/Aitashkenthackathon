/**
 * A table of an analytics result, rendered with the server's own column labels and units. The client only formats:
 * every value comes from the result (fiscal integrity, series, impact, sampling).
 */
import { Table, type TableColumn } from '../../design-system/components'
import { formatNumber } from '../../lib/format'
import { SEVERITY_LABEL, SIGNAL_CLASS_LABEL, stateLook, type ResultTableData } from './model'

type Row = unknown[]

function display(name: string, value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (name === 'state') return stateLook(String(value)).label
  if (name === 'signal_class') return SIGNAL_CLASS_LABEL[String(value)] ?? String(value)
  if (name === 'severity') return SEVERITY_LABEL[String(value)] ?? String(value)
  if (typeof value === 'boolean') return value ? 'ha' : 'yo‘q'
  if (typeof value === 'number') return formatNumber(value, Number.isInteger(value) ? 0 : 2)
  return String(value)
}

export function ResultTable({
  table,
  rows,
  caption,
}: {
  table: ResultTableData
  rows?: readonly Row[]
  caption?: string
}) {
  const columns: TableColumn<Row>[] = table.columns.map((c, i) => ({
    id: c.name,
    header: c.unit ? `${c.label_uz}, ${c.unit}` : c.label_uz,
    numeric: c.type === 'integer' || c.type === 'number' || c.type === 'decimal',
    isRowHeader: i === 0,
    cell: (row) => display(c.name, row[i]),
  }))
  const shown = rows ?? (table.rows as Row[])
  return (
    <Table
      caption={caption ?? table.title_uz}
      hideCaption
      columns={columns}
      rows={shown}
      getRowId={(row) => shown.indexOf(row).toString()}
    />
  )
}
