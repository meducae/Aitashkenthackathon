/**
 * Bozor kuzatuvi in the terminal's WATCH slot (directive 11 §8, rows 11.WATCH and 11.SYNC, decision 62). No props:
 * it reads and writes only the URL-backed terminal state, so every panel follows one selection.
 * - Market and region are the terminal's keys; registry and search stay in the panel.
 * - A row's product sets product_id, product_key, dataset_id, price_type and market (one history entry, so Back
 *   restores the previous selection); the row of state.product_key is highlighted.
 * - Hovering a row shares its product key (memory only); a product hovered in another view is highlighted lightly.
 * - The data origin is the terminal's (one per analysis), so classes are never mixed.
 */
import { useState } from 'react'
import { setTerminalHover, useTerminalHover, useTerminalState } from '../../workspace/terminal'
import type { MarketWatchQuery, MarketWatchRow } from '../ticker/types'
import { MarketWatchBody } from './MarketWatchPanel'
import { DEFAULT_FILTERS, type WatchFilters } from './model'
import styles from './MarketWatchPanel.module.css'

const SOURCE = 'watch'

export default function TerminalMarketWatch() {
  const [state, update] = useTerminalState()
  const hover = useTerminalHover()
  const [local, setLocal] = useState({ search: DEFAULT_FILTERS.search, registry: DEFAULT_FILTERS.registry })
  const filters: WatchFilters = { ...local, market: state.market ?? 'all', region: state.region ?? '' }
  const extraQuery: MarketWatchQuery =
    state.origin === 'observed' || state.origin === 'synthetic' ? { origin: state.origin } : {}

  const onFilters = (patch: Partial<WatchFilters>) => {
    const { market, region, ...rest } = patch
    if (Object.keys(rest).length > 0) setLocal((l) => ({ ...l, ...rest }))
    if (market !== undefined || region !== undefined) {
      update({
        ...(market !== undefined ? { market: market === 'all' ? null : market } : {}),
        ...(region !== undefined ? { region: region || null } : {}),
      })
    }
  }

  const onSelectRow = (row: MarketWatchRow) =>
    update({
      product_id: row.product_id,
      product_key: row.product_key,
      dataset_id: row.dataset_id,
      price_type: row.price_type,
      market: row.market_type === 'retail' ? 'retail' : 'exchange',
    })

  const onHoverRow = (row: MarketWatchRow | null) =>
    setTerminalHover(row ? { source: SOURCE, product_key: row.product_key } : null)

  return (
    <>
      {!state.product_key && (
        <p className={styles.hint}>Tovar tanlanmagan: qatordagi tovar nomini bosing, barcha panellar shu tovarga o‘tadi.</p>
      )}
      <MarketWatchBody
        filters={filters}
        onFilters={onFilters}
        extraQuery={extraQuery}
        selectedKey={state.product_key}
        hoveredKey={hover && hover.source !== SOURCE ? (hover.product_key ?? null) : null}
        onSelectRow={onSelectRow}
        onHoverRow={onHoverRow}
      />
    </>
  )
}
