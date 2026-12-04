/**
 * Linked detail inspector of the matrix: what the active cell is, which documented conditions it meets (from the API
 * legend), the source observations behind it and the row's current episode. Opening the episode leads to its
 * analytical page, not a modal.
 */
import { Badge, Button } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { Swap } from '../../design-system/motionPrimitives'
import { formatDate, formatDecimalString, formatPercent } from '../../lib/format'
import { STATUS_LABEL, formatPrice, orderedFlags, type LegendMap } from './matrixModel'
import type { MatrixCell, MatrixRow } from './types'
import styles from './UzexPage.module.css'

export interface CellInspectorProps {
  row: MatrixRow | undefined
  date: string | null
  cell: MatrixCell | undefined
  inEpisode: boolean
  legend: LegendMap
  /** The dataset's Uzbek name of the price type ("Minimal narx"). */
  priceTypeLabel?: string
  /** The catalogue's Uzbek product name by product key; the exchange's own spec then stays in the title. */
  productLabel?: (productKey: string) => string | undefined
  onOpenEpisode: (row: MatrixRow, date: string | null) => void
  onOpenSeries: (row: MatrixRow) => void
}

const SHOWN_IDS = 6

export function CellInspector({ row, date, cell, inEpisode, legend, priceTypeLabel, onOpenEpisode, onOpenSeries, productLabel }: CellInspectorProps) {
  if (!row) {
    return (
      <aside className={styles.inspector} aria-label="Tanlangan katak">
        <h2 className={styles.inspectorTitle}>Tanlangan katak</h2>
        <p className={styles.muted}>
          Katakni tanlang: sichqoncha bilan yoki matritsaga o‘tib strelkalar bilan. Enter epizod yoki korxona qatorini
          ochadi.
        </p>
      </aside>
    )
  }
  const unit = row.price_unit_label
  const flags = orderedFlags(cell)
  const ids = cell?.observation_ids ?? []
  const ep = row.current_episode
  return (
    <aside className={styles.inspector} aria-label="Tanlangan katak">
      {/* A new cell's details fade in quickly; refetches of the same cell do not replay. */}
      <Swap swapKey={`${row.series_key}@${date ?? ''}`} className={styles.inspectorBody} token="control" distance={0}>
      <div>
        <h2 className={styles.inspectorTitle}>{row.entity_label}</h2>
        <p className={styles.muted} title={productLabel?.(row.product_key) ? `Manba matni: ${row.spec_label}` : undefined}>
          {productLabel?.(row.product_key) ?? row.spec_label} · {row.product_key}
        </p>
        <p className={styles.inspectorMeta}>
          <Badge size="sm" icon={row.owner_verified ? 'verified' : 'question'}>
            {row.owner_id ? `Egasi: ${row.owner_id}` : 'Egasi ko‘rsatilmagan'}
            {row.owner_verified ? ' · tasdiqlangan' : ' · tasdiqlanmagan'}
          </Badge>
        </p>
      </div>

      <dl className={styles.facts}>
        <div>
          <dt>Narx turi</dt>
          <dd>
            {priceTypeLabel ?? row.price_type} · {unit}
          </dd>
        </div>
        {date && (
          <div>
            <dt>Sana</dt>
            <dd>{formatDate(date)}</dd>
          </div>
        )}
        {date && (
          <div>
            <dt>Holat</dt>
            <dd>{cell ? STATUS_LABEL[cell.status] : 'Maʼlumot yo‘q'}</dd>
          </div>
        )}
        {cell?.status === 'observed' && (
          <>
            <div>
              <dt>Narx</dt>
              <dd className={styles.figure}>{formatPrice(cell.price, unit)}</dd>
            </div>
            <div>
              <dt>Kunlik o‘zgarish r</dt>
              <dd className={styles.figure}>
                {formatPercent(cell.change_pct, 2)}
                {cell.change_abs ? ` (${formatDecimalString(cell.change_abs, 0)} ${unit})` : ''}
              </dd>
            </div>
          </>
        )}
        <div>
          <dt>Oynadagi o‘zgarish</dt>
          <dd className={styles.figure}>{formatPercent(row.period_change_pct, 2)}</dd>
        </div>
        <div>
          <dt>Oynadagi epizodlar</dt>
          <dd className={styles.figure}>{row.episodes_in_window}</dd>
        </div>
      </dl>

      {flags.length > 0 && (
        <section aria-label="Katak shartlari">
          <h3 className={styles.inspectorSub}>Shartlar</h3>
          <ul className={styles.flagList}>
            {flags.map((flag) => {
              const item = legend.get(flag)
              const isCondition = item?.tone === 'flag'
              return (
                <li key={flag} data-tone={isCondition ? 'critical' : undefined}>
                  <Icon name={isCondition ? 'critical' : 'info'} size={16} />
                  <div>
                    <p className={styles.flagMeaning}>{item?.meaning_uz ?? flag}</p>
                    {item?.condition && <p className={styles.flagCondition}>{item.condition}</p>}
                    {item?.legal_basis && <p className={styles.flagCondition}>Asos: {item.legal_basis}</p>}
                  </div>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {ids.length > 0 && (
        <section aria-label="Manba kuzatuvlari">
          <h3 className={styles.inspectorSub}>Manba kuzatuvlari ({ids.length})</h3>
          <ul className={styles.idList}>
            {ids.slice(0, SHOWN_IDS).map((id) => (
              <li key={id}>
                <code>{id}</code>
              </li>
            ))}
            {ids.length > SHOWN_IDS && <li className={styles.muted}>yana {ids.length - SHOWN_IDS} ta: epizod sahifasida</li>}
          </ul>
        </section>
      )}

      <section aria-label="Joriy epizod">
        <h3 className={styles.inspectorSub}>Joriy epizod</h3>
        {ep ? (
          <dl className={styles.facts}>
            <div>
              <dt>Davr</dt>
              <dd>
                {formatDate(ep.start_date)} – {formatDate(ep.end_date)}
              </dd>
            </div>
            <div>
              <dt>Oldingi → oxirgi narx</dt>
              <dd className={styles.figure}>
                {formatPrice(ep.before_price)} → {formatPrice(ep.end_price, unit)}
              </dd>
            </div>
            <div>
              <dt>Jami o‘sish R</dt>
              <dd className={styles.figure}>{formatPercent(ep.cumulative_pct, 2)}</dd>
            </div>
            <div>
              <dt>O‘sishlar</dt>
              <dd className={styles.figure}>
                {ep.increases} · {ep.status === 'ongoing' ? 'davom etmoqda' : 'yopilgan'}
              </dd>
            </div>
          </dl>
        ) : (
          <p className={styles.muted}>Bu qatorda oynada davom etayotgan epizod yo‘q.</p>
        )}
      </section>

      <div className={styles.inspectorActions}>
        {(inEpisode || ep) && (
          <Button variant="primary" size="sm" iconStart="graph" onPress={() => onOpenEpisode(row, inEpisode ? date : null)}>
            Epizod tahlili
          </Button>
        )}
        <Button size="sm" iconStart="chart2" onPress={() => onOpenSeries(row)}>
          Korxona narx qatori
        </Button>
      </div>
      </Swap>
    </aside>
  )
}
