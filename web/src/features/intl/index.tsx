/**
 * Lazily loaded panels of the intl area (never in the first-load chunk).
 * - LazyMarketWatchPanel: the framed "Bozor kuzatuvi" panel for a page grid.
 * - LazyMarketWatchView: its unframed body with its own filters.
 * - LazyTerminalMarketWatch: the terminal's WATCH slot, synchronised through the terminal state (no props); its module
 *   `./TerminalMarketWatch` default-exports the same component for a host's own lazy import.
 */
import { Suspense, lazy } from 'react'
import { Skeleton } from '../../design-system/components/Skeleton'
import type { MarketWatchViewProps } from './MarketWatchPanel'

const Panel = lazy(() => import('./MarketWatchPanel'))
const View = lazy(() => import('./MarketWatchPanel').then((m) => ({ default: m.MarketWatchView })))
const Terminal = lazy(() => import('./TerminalMarketWatch'))
const Heatmap = lazy(() => import('./MarketHeatmap'))

export function LazyMarketWatchPanel(props: MarketWatchViewProps) {
  return (
    <Suspense fallback={<Skeleton shape="block" height="16rem" />}>
      <Panel {...props} />
    </Suspense>
  )
}

export function LazyMarketWatchView(props: MarketWatchViewProps) {
  return (
    <Suspense fallback={<Skeleton shape="block" height="16rem" />}>
      <View {...props} />
    </Suspense>
  )
}

export function LazyTerminalMarketWatch() {
  return (
    <Suspense fallback={<Skeleton shape="block" height="16rem" />}>
      <Terminal />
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
