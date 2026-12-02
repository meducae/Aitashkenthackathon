/**
 * Market response of a paired run: the baseline and the scenario as separate series, each with its replicate interval,
 * the paired difference from the compare service, and the external factor and cost paths that carried the shock.
 */
import { useMemo } from 'react'
import type { ChartDescriptor } from '../../api/generated/contracts'
import { colIdx, pairDescriptor, rowsFor, sideBySide, SIM_LABEL, tableOf } from './model'
import { SimChart } from './parts'
import type { AnalyticResult, ResultTable } from './types'
import styles from './Simulator.module.css'

export interface ResponseChartsProps {
  scenario: AnalyticResult
  baseline: AnalyticResult | null
  compare: AnalyticResult | null
  product: string | null
}

export function ResponseCharts({ scenario, baseline, compare, product }: ResponseChartsProps) {
  const sPaths = tableOf(scenario, 'price_paths')
  const bPaths = tableOf(baseline ?? undefined, 'price_paths')
  const sFactors = tableOf(scenario, 'factors')
  const bFactors = tableOf(baseline ?? undefined, 'factors')
  const diff = tableOf(compare ?? undefined, 'differences')

  const price = useMemo(
    () => (sPaths ? sideBySide(bPaths ?? null, sPaths, product, [{ name: 'price_wavg', lo: 'price_wavg_lo', hi: 'price_wavg_hi' }]) : null),
    [sPaths, bPaths, product],
  )
  const cost = useMemo(() => (sPaths ? sideBySide(bPaths ?? null, sPaths, product, [{ name: 'cost_mean' }]) : null), [sPaths, bPaths, product])
  const fx = useMemo(
    () => (sFactors ? sideBySide(bFactors ?? null, sFactors, null, [{ name: 'usd_uzs', lo: 'usd_uzs_lo', hi: 'usd_uzs_hi' }]) : null),
    [sFactors, bFactors],
  )
  const diffTable = useMemo(() => {
    if (!diff) return null
    const rows = rowsFor(diff, product)
    return { ...diff, rows, row_count: rows.length }
  }, [diff, product])

  return (
    <div className={styles.chartGrid}>
      {price && (
        <div className={styles.chartWide}>
          <SimChart
            table={price}
            descriptor={pairDescriptor(price, 'price_wavg', {
              title: 'Narx yo‘li: bazaviy va ssenariy',
              yLabel: 'Savdo bilan tortilgan narx',
              lo: 'price_wavg_lo',
              hi: 'price_wavg_hi',
            })}
            caption="Har bir hisob o‘z chizig‘i va o‘z oralig‘i bilan (replikatsiyalar bo‘yicha 2,5–97,5 persentil)."
          />
        </div>
      )}
      {diffTable && diffTable.rows.length > 0 && (
        <div className={styles.chartWide}>
          <SimChart table={diffTable} descriptor={diffDescriptor(diffTable)} caption="Bir xil tasodifiy sonlar bilan juftlangan replikatsiyalar farqi." />
        </div>
      )}
      {fx && colIdx(fx, 'usd_uzs_s') >= 0 && (
        <SimChart
          table={fx}
          height={240}
          descriptor={pairDescriptor(fx, 'usd_uzs', { title: 'Tashqi omil: USD/UZS (simulyatsiya yo‘li)', yLabel: 'USD/UZS', lo: 'usd_uzs_lo', hi: 'usd_uzs_hi' })}
        />
      )}
      {cost && colIdx(cost, 'cost_mean_s') >= 0 && (
        <SimChart table={cost} height={240} descriptor={pairDescriptor(cost, 'cost_mean', { title: 'O‘rtacha tannarx', yLabel: 'Tannarx' })} />
      )}
    </div>
  )
}

function diffDescriptor(table: ResultTable): ChartDescriptor {
  return {
    protocol_version: 'chart.v1',
    chart_type: 'line',
    title: 'Ssenariy − bazaviy narx farqi',
    description: SIM_LABEL,
    query_result_id: table.name,
    table: table.name,
    x_axis: { column: 'period', scale: 'time' },
    y_axes: [{ column: 'diff_pct', label: 'Farq', zero_based: false }],
    series: [{ y_column: 'diff_pct', label: 'Farq', kind: 'line', role: 'primary', band: ['diff_pct_lo', 'diff_pct_hi'] }],
  }
}
