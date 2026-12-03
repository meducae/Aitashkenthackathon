/**
 * A table of a retail analytics result with the server's own column labels and units. Codes (availability states,
 * relations, methods, events, promotion outcomes, signals) get their Uzbek labels; money stays the server's exact
 * value, only grouped for reading. Availability states are status badges; the server's price changes (change_pct,
 * increase_pct) read in the market colours, with the sign and an arrow printed so colour is never the only cue.
 */
import { useState, type ReactNode } from 'react'
import { Badge, Pagination, Table, type TableColumn } from '../../../design-system/components'
import { formatNumber } from '../../../lib/format'
import { label, STATE, type ResultTableData } from './model'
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

const STATE_COLUMNS = new Set(['availability_status', 'from_state', 'to_state'])
/** Price changes the server computed (per cent); nothing is computed here. */
const CHANGE_COLUMNS = new Set(['change_pct', 'increase_pct'])

function render(name: string, type: string, value: unknown): ReactNode {
  if (value !== null && value !== undefined && value !== '') {
    const state = STATE_COLUMNS.has(name) ? STATE[String(value)] : undefined
    if (state)
      return (
        <Badge tone={state.tone} size="sm">
          {state.label}
        </Badge>
      )
    const n = Number(value)
    if (CHANGE_COLUMNS.has(name) && Number.isFinite(n) && n !== 0) {
      const up = n > 0
      return (
        <span className={up ? styles.up : styles.down}>
          <span aria-hidden="true">{up ? '▲' : '▼'} </span>
          {up ? '+' : '−'}
          {formatNumber(Math.abs(n), Number.isInteger(n) ? 0 : 1)}
        </span>
      )
    }
  }
  return display(name, type, value)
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
      cell: (row: Row) => render(c.name, c.type, row[i]),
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
