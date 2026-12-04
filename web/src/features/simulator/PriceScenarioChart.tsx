/**
 * The chosen seller's observed prices (solid) and the one-month scenario (dashed: chart.v1 series role `scenario`),
 * drawn by the shared ResultChart so it looks like every other result. The scenario segment runs from the base day's
 * observed price to the computed price «+1 oy»: an end point, not a dated forecast, so the x axis is categorical.
 */
import { useMemo } from 'react'
import { ResultChart } from '../../charts/ResultChart'
import { type EntityRow, NO_UNIT_UZ, scenarioChart } from './priceScenario'
import type { ResultTable } from './types'
import styles from './Simulator.module.css'

export function PriceScenarioChart({
  lookback,
  row,
  entityLabel,
  observedLabel,
}: {
  lookback: ResultTable
  row: EntityRow
  entityLabel: string
  observedLabel: string
}) {
  const { table, descriptor, hasScenario } = useMemo(
    () => scenarioChart(lookback, row, entityLabel, observedLabel),
    // the row's drawn fields, not its identity (a new object on every answer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [lookback, row.entity_id, row.base_date, row.scenario_price, row.unit, entityLabel, observedLabel],
  )
  return (
    <figure className={styles.figure}>
      <figcaption className={styles.figcaption}>
        <span className={styles.figTitle}>
          {descriptor.title}
          {`, ${row.unit ?? NO_UNIT_UZ}`}
        </span>
      </figcaption>
      <ResultChart descriptor={descriptor} table={table} height={280} />
      <p className={styles.note}>
        Uzluksiz chiziq: {observedLabel}. Uzuk chiziq: asos kunidagi kuzatilgan narxdan bir oylik shartli hisobgacha; bu
        prognoz emas, oraliq kunlar hisoblanmagan.
        {!hasScenario && ' Bu sotuvchi uchun ssenariy natijasi yo‘q (holat jadvalda).'}
      </p>
    </figure>
  )
}
