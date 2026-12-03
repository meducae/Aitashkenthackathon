/**
 * Lazily loaded panels of the intl area (never in the first-load chunk), for the /monitoring grid:
 * - LazyMarketWatchPanel: the framed "Bozor kuzatuvi" panel;
 * - LazyMarketHeatmap: the framed product heatmap.
 * The terminal slots import their modules lazily themselves: `./TerminalMarketWatch` (the WATCH slot) and
 * `./TerminalMarketHeatmap` (the /issiqlik canvas), each a default export with no props.
 */
import { Suspense, lazy } from 'react'
import { Skeleton } from '../../design-system/components/Skeleton'

const Panel = lazy(() => import('./MarketWatchPanel'))
const Heatmap = lazy(() => import('./MarketHeatmap'))

export function LazyMarketWatchPanel() {
  return (
    <Suspense fallback={<Skeleton shape="block" height="16rem" />}>
      <Panel />
    </Suspense>
  )
}

/** The product heatmap (equal tiles, change colours), for the top of /monitoring. */
export function LazyMarketHeatmap() {
  return (
    <Suspense fallback={<Skeleton shape="block" height="10rem" />}>
      <Heatmap />
    </Suspense>
  )
}
