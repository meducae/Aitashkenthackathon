/**
 * PriceChart: price time series on TradingView Lightweight Charts™ (directive 11 §10). Features import this, never the
 * library: it loads lazily in its own chunk with a box of the chart's height in the meantime, so nothing shifts.
 * Analytical graphics (treemaps, distributions, matrices) stay on ECharts through <Chart>.
 */
import { lazy, Suspense } from 'react'
import { Skeleton } from '../design-system/components'
import type { PriceChartProps } from './price/PriceChartView'

const PriceChartView = lazy(() => import('./price/PriceChartView'))

export function PriceChart(props: PriceChartProps) {
  return (
    <Suspense fallback={<Skeleton shape="block" height={`${(props.height ?? 320) + 64}px`} />}>
      <PriceChartView {...props} />
    </Suspense>
  )
}

export type { PriceChartProps }
export type {
  PriceBand,
  PriceDisclosure,
  PriceEpisode,
  PriceLevel,
  PriceMarker,
  PriceMarkerKind,
  PricePoint,
  PriceRangePoint,
  PriceSeries,
  SeriesRole,
} from './price/model'
