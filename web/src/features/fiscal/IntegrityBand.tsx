/**
 * Integrity of one path's receipts (GET /fiscal/integrity/summary): receipts per reliability state as a bar chart,
 * and the rules with open signals as a dense matrix. A signal is a reason for review, never a finding of wrongdoing.
 */
import type { ReactNode } from 'react'
import { Chart } from '../../charts/Chart'
import type { AnalyticResult } from './api'
import { stateBars, statesOption } from './charts'
import { cell, tableOf } from './model'
import { ResultTable } from './ResultTable'
import styles from './FiscalPage.module.css'

/** The band's frame; also wraps a loading, denied or failed summary. */
export function IntegrityFrame({ children }: { children: ReactNode }) {
  return (
    <section className={styles.band} aria-labelledby="integrity-title">
      <div className={styles.regionHead}>
        <h2 id="integrity-title" className={styles.regionTitle}>
          Yaxlitlik
        </h2>
        <span className={styles.muted}>Signal tekshirish sababi, xulosa emas</span>
      </div>
      {children}
    </section>
  )
}

export function IntegrityBand({ result }: { result: AnalyticResult }) {
  const byState = tableOf(result, 'by_state')
  const byRule = tableOf(result, 'by_rule')
  const bars = byState ? stateBars(byState) : []
  const openRules = byRule ? (byRule.rows as unknown[][]).filter((row) => Number(cell(byRule, row, 'signals') ?? 0) > 0) : []
  return (
    <IntegrityFrame>
      <div className={styles.bandGrid}>
        <div className={styles.bandMain}>
          <h3 className={styles.subTitle}>Ishonchlilik holatlari</h3>
          {bars.length > 0 ? (
            <Chart
              height={24 + 30 * bars.length}
              ariaLabel={`Ishonchlilik holatlari bo‘yicha cheklar: ${bars.map((b) => `${b.label} ${b.receipts}`).join(', ')}.`}
              deps={[bars]}
              build={(theme, base) => statesOption(bars, theme, base)}
            />
          ) : (
            <p className={styles.muted}>Holatlar hali hisoblanmagan.</p>
          )}
        </div>
        <div className={styles.bandSide}>
          <h3 className={styles.subTitle}>Ochiq signallar qoida bo‘yicha</h3>
          {byRule && openRules.length > 0 ? (
            <ResultTable table={byRule} rows={openRules} caption="Ochiq signallar qoida bo‘yicha" />
          ) : (
            <p className={styles.muted}>Ochiq signal yo‘q.</p>
          )}
        </div>
      </div>
    </IntegrityFrame>
  )
}
