/** The receipt ledger of one path or of the synthetic sample (one data class), newest first, with a reliability-state
 * filter and paging. */
import { useState } from 'react'
import { Button, Pagination, Select, Table, type TableColumn } from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { RECEIPTS_PAGE_SIZE, useReceipts, type ReceiptSummary, type ViewSource } from './api'
import { money, STATE_LOOK } from './model'
import { queryState } from './QueryState'
import { StateBadge } from './ReceiptInspector'
import styles from './FiscalPage.module.css'

const ALL = 'all'

export function Ledger({
  source,
  openId,
  onOpen,
}: {
  source: ViewSource
  openId: string | null
  onOpen: (id: string) => void
}) {
  const [state, setState] = useState<string | null>(null)
  const [offset, setOffset] = useState(0)
  const receiptsQ = useReceipts(source, state, offset)
  const blocked = queryState(receiptsQ, 'Cheklar', 'fiscal.read')
  const page = receiptsQ.data
  const total = page?.total ?? 0
  const columns: TableColumn<ReceiptSummary>[] = [
    {
      id: 'time',
      header: 'Vaqt',
      isRowHeader: true,
      cell: (r) => (
        <Button
          size="sm"
          variant={r.id === openId ? 'secondary' : 'tertiary'}
          aria-current={r.id === openId ? 'true' : undefined}
          onPress={() => onOpen(r.id)}
          aria-label={`Chekni inspektorda ochish: ${formatDateTime(r.purchased_at)}, ${r.merchant}`}
        >
          {formatDateTime(r.purchased_at)}
        </Button>
      ),
    },
    { id: 'merchant', header: 'Sotuvchi', cell: (r) => <code>{r.merchant}</code> },
    { id: 'branch', header: 'Filial', cell: (r) => r.branch ?? '—' },
    { id: 'total', header: 'JAMI', numeric: true, cell: (r) => money(r.total_amount) },
    { id: 'state', header: 'Holat', cell: (r) => <StateBadge state={r.reliability_state} /> },
    { id: 'signals', header: 'Signal', numeric: true, cell: (r) => formatNumber(r.signal_count) },
  ]
  return (
    <div className={styles.ledger}>
      <div className={styles.regionHead}>
        <h2 className={styles.regionTitle}>Chek daftari</h2>
        <Select
          label="Holat"
          options={[{ id: ALL, label: 'Barcha holatlar' }, ...Object.entries(STATE_LOOK).map(([id, l]) => ({ id, label: l.label }))]}
          selectedKey={state ?? ALL}
          onSelectionChange={(key) => {
            setState(key === null || key === ALL ? null : String(key))
            setOffset(0)
          }}
          className={styles.filter}
        />
      </div>
      {blocked ?? (
        <>
          <Table
            caption="Chek daftari"
            hideCaption
            columns={columns}
            rows={page?.items ?? []}
            getRowId={(r) => r.id}
            isRowHighlighted={(r) => r.id === openId}
            emptyMessage="Bu holatda chek yo‘q."
          />
          {total > RECEIPTS_PAGE_SIZE && (
            <Pagination
              hasPrevious={offset > 0}
              hasNext={offset + RECEIPTS_PAGE_SIZE < total}
              onPrevious={() => setOffset(Math.max(0, offset - RECEIPTS_PAGE_SIZE))}
              onNext={() => setOffset(offset + RECEIPTS_PAGE_SIZE)}
              summary={`${formatNumber(offset + 1)}–${formatNumber(Math.min(offset + RECEIPTS_PAGE_SIZE, total))} / ${formatNumber(total)}`}
            />
          )}
        </>
      )}
    </div>
  )
}
