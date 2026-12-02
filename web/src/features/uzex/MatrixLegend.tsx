/**
 * The legend is the API's: each flag with its meaning, exact condition, threshold version and legal basis. The
 * swatches reuse the matrix's own cell styles so the key and the grid can never disagree.
 */
import { Disclosure } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import type { LegendItem, MonitoringRule } from './types'
import gridStyles from './MatrixGrid.module.css'
import styles from './UzexPage.module.css'

function Swatch({ item }: { item: LegendItem }) {
  const episode = item.flag === 'episode' || item.flag === 'episode_start'
  const critical = item.tone === 'flag'
  return (
    <span
      className={`${gridStyles.cell} ${gridStyles.swatch}`}
      data-span={episode ? (item.flag === 'episode_start' ? 'start' : 'mid') : undefined}
      data-tone={critical ? 'critical' : undefined}
      data-status="observed"
      aria-hidden="true"
    >
      {critical ? <Icon name="critical" size={12} className={gridStyles.flagIcon} /> : null}
      {item.flag === 'increase' && <Icon name="tick-up" size={12} />}
      {item.flag === 'decrease' && <Icon name="tick-down" size={12} />}
      {item.flag === 'unchanged' && <span>0%</span>}
      {item.flag === 'below_min_move' && <span>≈</span>}
    </span>
  )
}

export function MatrixLegend({
  legend,
  rules,
  limitations,
}: {
  legend: readonly LegendItem[]
  rules: readonly MonitoringRule[]
  limitations: readonly string[]
}) {
  return (
    <div className={styles.legend}>
      <ul className={styles.legendList} aria-label="Belgilar">
        {legend.map((item) => (
          <li key={item.flag}>
            <Swatch item={item} />
            <span>{item.meaning_uz}</span>
          </li>
        ))}
        <li>
          <span className={`${gridStyles.cell} ${gridStyles.swatch}`} data-status="missing" aria-hidden="true">
            <span className={gridStyles.gapText}>yo‘q</span>
          </span>
          <span>Savdo kuni, kuzatuv yo‘q (o‘zgarmagan narx emas)</span>
        </li>
        <li>
          <span className={`${gridStyles.cell} ${gridStyles.swatch}`} data-status="non_trading" aria-hidden="true">
            <span className={gridStyles.gapText}>–</span>
          </span>
          <span>Savdo kuni emas</span>
        </li>
      </ul>
      <Disclosure title="Shartlar, qoidalar va cheklovlar" headingLevel={3}>
        <div className={styles.legendDetail}>
          <table className={styles.plainTable}>
            <caption className={styles.srOnly}>Belgilar shartlari</caption>
            <thead>
              <tr>
                <th scope="col">Belgi</th>
                <th scope="col">Shart</th>
                <th scope="col">Asos</th>
              </tr>
            </thead>
            <tbody>
              {legend.map((item) => (
                <tr key={item.flag}>
                  <th scope="row">{item.meaning_uz}</th>
                  <td>{item.condition}</td>
                  <td>{item.legal_basis ?? '–'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {rules.length > 0 && (
            <table className={styles.plainTable}>
              <caption className={styles.srOnly}>Monitoring qoidalari</caption>
              <thead>
                <tr>
                  <th scope="col">Qoida</th>
                  <th scope="col">Versiya</th>
                  <th scope="col">Parametrlar</th>
                  <th scope="col">Huquqiy asos</th>
                </tr>
              </thead>
              <tbody>
                {rules.map((rule) => (
                  <tr key={`${rule.rule_id}@${rule.version}`}>
                    <th scope="row">
                      {rule.description_uz}
                      <br />
                      <code>{rule.rule_id}</code>
                      {!rule.active && <span className={styles.muted}> · faol emas</span>}
                    </th>
                    <td>
                      <code>{rule.version}</code>
                    </td>
                    <td>
                      {Object.entries(rule.params).map(([k, v]) => (
                        <span key={k} className={styles.param}>
                          <code>{k}</code> = {String(v)}
                        </span>
                      ))}
                    </td>
                    <td>{rule.legal_basis ?? '–'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {limitations.length > 0 && (
            <ul className={styles.limitations} aria-label="Cheklovlar">
              {limitations.map((text) => (
                <li key={text}>{text}</li>
              ))}
            </ul>
          )}
        </div>
      </Disclosure>
    </div>
  )
}
