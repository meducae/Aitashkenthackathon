/**
 * Lazily loaded panels of the intl area (never in the first-load chunk).
 * - LazyMarketWatchPanel: the framed "Bozor kuzatuvi" panel for a page grid.
 * - LazyMarketWatchView: its unframed body for the terminal's watch slot ({ title: 'Kuzatuv', content: <LazyMarketWatchView /> }).
 */
import { Suspense, lazy } from 'react'
import { Skeleton } from '../../design-system/components/Skeleton'
import type { MarketWatchViewProps } from './MarketWatchPanel'

const Panel = lazy(() => import('./MarketWatchPanel'))
const View = lazy(() => import('./MarketWatchPanel').then((m) => ({ default: m.MarketWatchView })))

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
