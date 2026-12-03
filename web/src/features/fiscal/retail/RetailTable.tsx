/**
 * A table of a retail analytics result with the server's own column labels and units. Codes (availability states,
 * relations, methods, events, promotion outcomes, signals) get their Uzbek labels; money stays the server's exact
 * value, only grouped for reading.
 */
import { useState } from 'react'
import { Pagination, Table, type TableColumn } from '../../../design-system/components'
import { formatNumber } from '../../../lib/format'
import { label, type ResultTableData } from './model'
import styles from './RetailPage.module.css'

type Row = unknown[]

function display(name: string, type: string, value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  const named = label(name, value)
  if (named !== null) return named
  if (typeof value === 'boolean') return value ? 'ha' : 'yo‘q'
  if (type === 'decimal') {
    const n = Number(value)
    return Number.isFinite(n) ? formatNumber(n, Number.isInteger(n) ? 0 : 2) : String(value)
  }
  if (typeof value === 'number') return formatNumber(value, Number.isInteger(value) ? 0 : 2)
  return String(value)
}

/** Long results page on the client (the rows are already loaded, so the counts are exact). */
export const PAGE_SIZE = 25

export function RetailTable({
  table,
  hide = [],
  rows,
}: {
  table: ResultTableData
  hide?: readonly string[]
  rows?: readonly Row[]
}) {
  const [page, setPage] = useState(0)
  const columns: TableColumn<Row>[] = table.columns
    .map((c, i) => ({ c, i }))
    .filter(({ c }) => !hide.includes(c.name))
    .map(({ c, i }, n) => ({
      id: c.name,
      header: c.unit ? `${c.label_uz}, ${c.unit}` : c.label_uz,
      numeric: c.type === 'integer' || c.type === 'number' || c.type === 'decimal',
      isRowHeader: n === 0,
      cell: (row: Row) => display(c.name, c.type, row[i]),
    }))
  const all = rows ?? (table.rows as Row[])
  const pages = Math.max(1, Math.ceil(all.length / PAGE_SIZE))
  const current = Math.min(page, pages - 1)
  const start = current * PAGE_SIZE
  const shown = all.slice(start, start + PAGE_SIZE)
  return (
    <div className={styles.tableBlock}>
      <Table
        caption={table.title_uz}
        hideCaption
        columns={columns}
        rows={shown}
        getRowId={(row) => String(start + shown.indexOf(row))}
      />
      {pages > 1 && (
        <Pagination
          label={table.title_uz}
          hasPrevious={current > 0}
          hasNext={current < pages - 1}
          onPrevious={() => setPage(current - 1)}
          onNext={() => setPage(current + 1)}
          summary={`${formatNumber(start + 1)}–${formatNumber(start + shown.length)} / ${formatNumber(all.length)}`}
        />
      )}
    </div>
  )
}
