/**
 * The Monitoring selection row (directive 12 §3, 15 §13): the product and the region every panel below follows. Both
 * write the terminal state (product_key, region), which the 3D map and the market panels read, so a link, Back and a
 * return from a signal keep them. Products are the regional dataset's own (narx.stat.uz), as the map shows them.
 * «Narx terminalida ochish» opens the chosen series on /grafik with this context (directive 14 §9).
 */
import { Link, Select } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { terminalHref, useTerminalState } from '../../workspace/terminal'
import { UZBEKISTAN_REGIONS } from '../local/regions'
import { pickProductKey, regionalSource } from './regions'
import { useObservationCatalogue } from './api'
import styles from './MonitoringPage.module.css'

/** «Respublika»: no region chosen (the key is empty in the URL). */
const REPUBLIC = 'respublika'

export function SelectionRow() {
  const [state, update] = useTerminalState()
  const catalogueQ = useObservationCatalogue()
  const source = regionalSource(catalogueQ.data ?? [])
  const key = source ? pickProductKey(source.dataset, state.product_key) : undefined
  const products = source
    ? [...source.dataset.product_keys].sort((a, b) => a.label.localeCompare(b.label, 'uz')).map((k) => ({ id: k.product_key, label: k.label }))
    : []
  const regions = [
    { id: REPUBLIC, label: 'Respublika' },
    ...[...UZBEKISTAN_REGIONS].sort((a, b) => a.statName.localeCompare(b.statName, 'uz')).map((r) => ({ id: r.soato, label: r.statName })),
  ]

  return (
    <div className={styles.selection} role="group" aria-label="Tanlov">
      <Select
        label="Mahsulot"
        options={products}
        selectedKey={key?.product_key ?? null}
        isDisabled={products.length === 0}
        onSelectionChange={(k) => k !== null && update({ product_key: String(k) })}
        className={styles.selectionField}
      />
      <Select
        label="Hudud"
        options={regions}
        selectedKey={state.region ?? REPUBLIC}
        onSelectionChange={(k) => k !== null && update({ region: k === REPUBLIC ? null : String(k), district: null })}
        className={styles.selectionField}
      />
      {source && key && (
        // The series shown here, with the region and week; never a key that belongs to another context (the sample
        // mode, an enterprise, an event, a case or a run), so nothing stale reaches the terminal.
        <Link
          href={terminalHref('/grafik', state, {
            product_key: key.product_key,
            dataset_id: source.dataset.dataset_id,
            price_type: source.priceType,
            origin: null,
            entity: null,
            event: null,
            case: null,
            run: null,
          })}
          className={styles.selectionButton}
        >
          <Icon name="chart" size={16} />
          Narx terminalida ochish
        </Link>
      )}
    </div>
  )
}
