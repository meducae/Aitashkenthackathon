/**
 * Consumer impact of a paired run (GET /simulation/runs/{id}/consumer-impact): the fixed-basket difference, the change in
 * simulated expenditure, the quantity change and the consumer-surplus change, each with its replicate interval, by month.
 * A positive difference is simulated excess expenditure under the scenario's assumptions, not a damage or an overcharge.
 */
import { ErrorState, Notice, Skeleton, Table, type TableColumn } from '../../design-system/components'
import { problemMessage } from '../../api/client'
import { formatMonth } from '../../lib/format'
import { useConsumerImpact } from './api'
import {
  cellOf,
  columnOf,
  factOf,
  formatCell,
  formatInterval,
  numOf,
  SIM_LABEL,
  tableOf,
} from './model'
import { SimChart } from './parts'
import type { AnalyticResult, ResultTable } from './types'
import styles from './Simulator.module.css'

const FACTS = ['fixed_basket_diff', 'per_unit_diff', 'exp_change', 'q_change_pct', 'dcs'] as const

export function ImpactPanel({ scenarioRunId, hasBaseline }: { scenarioRunId: string; hasBaseline: boolean }) {
  const total = useConsumerImpact(hasBaseline ? scenarioRunId : null, 'total')
  const month = useConsumerImpact(hasBaseline ? scenarioRunId : null, 'month')

  if (!hasBaseline) {
    return <Notice tone="info" live="off" title="Juftlangan bazaviy hisob yo‘q">Iste’molchiga ta’sir faqat bazaviy hisob bilan juftlangan ssenariyda hisoblanadi.</Notice>
  }
  if (total.isError) return <ErrorState description={problemMessage(total.error)} onRetry={() => void total.refetch()} headingLevel={3} />
  if (!total.data) return <Skeleton shape="block" height="12rem" />
  if (total.data.eligibility?.eligible === false) {
    return (
      <Notice tone="info" live="off" title="Hisoblab bo‘lmadi">
        {(total.data.eligibility?.reasons ?? []).join(' ') || 'Tanlovda kuzatuv yo‘q.'}
      </Notice>
    )
  }
  return (
    <div className={styles.stackLg}>
      <ImpactFacts result={total.data} />
      {month.data && <MonthChart result={month.data} />}
      <ul className={styles.limitations}>
        {(total.data.quality?.limitations ?? []).map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
    </div>
  )
}

/** The totals as the server reports them: value and the replicate-interval note it attached (its wording, unchanged). */
export function ImpactFacts({ result, compact = false }: { result: AnalyticResult; compact?: boolean }) {
  const facts = FACTS.map((name) => factOf(result, name)).filter((f) => f !== undefined)
  return (
    <dl className={compact ? styles.factsCompact : styles.facts}>
      {facts.map((f) => (
        <div key={f.name} className={styles.fact}>
          <dt>{f.label_uz}</dt>
          <dd>
            <strong>{formatCell(typeof f.value === 'number' ? f.value : null, { unit: f.unit ?? null } as never, f.unit === '%' ? 2 : 0)}</strong>
            {f.note && <span className={styles.factNote}>{f.note}</span>}
          </dd>
        </div>
      ))}
    </dl>
  )
}

function MonthChart({ result }: { result: AnalyticResult }) {
  const table = tableOf(result, 'impact')
  if (!table || table.rows.length === 0) return null
  const chartTable: ResultTable = { ...table, columns: table.columns.map((c) => (c.name === 'month' ? { ...c, name: 'period' } : c)) }
  const col = columnOf(table, 'fixed_basket_diff')
  const columns: TableColumn<unknown[]>[] = [
    { id: 'month', header: 'Oy', isRowHeader: true, cell: (r) => formatMonth(String(cellOf(table, r, 'month'))) },
    { id: 'diff', header: 'Qat’iy savat farqi', numeric: true, cell: (r) => formatCell(numOf(table, r, 'fixed_basket_diff'), col) },
    {
      id: 'interval',
      header: 'Replikatsiya oralig‘i',
      numeric: true,
      cell: (r) => formatInterval(numOf(table, r, 'fixed_basket_diff_lo'), numOf(table, r, 'fixed_basket_diff_hi'), col),
    },
    { id: 'unit', header: 'Bir birlikka', numeric: true, cell: (r) => formatCell(numOf(table, r, 'per_unit_diff'), columnOf(table, 'per_unit_diff')) },
    { id: 'q', header: 'Miqdor o‘zgarishi', numeric: true, cell: (r) => formatCell(numOf(table, r, 'q_change_pct'), columnOf(table, 'q_change_pct'), 2) },
  ]
  return (
    <>
      <SimChart
        table={chartTable}
        height={240}
        descriptor={{
          protocol_version: 'chart.v1',
          chart_type: 'bar',
          title: 'Qat’iy savat farqi oylar bo‘yicha',
          description: SIM_LABEL,
          query_result_id: chartTable.name,
          table: chartTable.name,
          x_axis: { column: 'period', scale: 'category' },
          y_axes: [{ column: 'fixed_basket_diff', label: 'Σ(Ps−Pb)·Q_mos', zero_based: true }],
          series: [{ y_column: 'fixed_basket_diff', label: 'Qat’iy savat farqi', kind: 'bar', role: 'primary' }],
        }}
      />
      <Table caption="Iste’molchiga ta’sir oylar bo‘yicha (simulyatsiya)" columns={columns} rows={table.rows} getRowId={(r) => String(cellOf(table, r, 'month'))} />
    </>
  )
}
