/**
 * /issiqlik, the heatmap mode of the terminal (directive 11 §12): one equal tile per product coloured by its observed
 * change (intl's MarketHeatmap over the market read model), the market watch, the regional map and the top movers, all
 * over the one terminal state. Every number comes from the services; this page only composes their panels.
 */
import { lazy, Suspense, useEffect } from 'react'
import { Skeleton } from '../../design-system/components'
import { TerminalLayout } from '../../workspace/terminal'

const MarketHeatmap = lazy(() => import('../intl/MarketHeatmap'))
const TerminalMarketWatch = lazy(() => import('../intl/TerminalMarketWatch'))
const TerminalMapPanel = lazy(() => import('../local/spatial/TerminalMapPanel'))
const TerminalTopMovers = lazy(() => import('../ticker/TopMovers'))

export default function HeatmapTerminalPage() {
  useEffect(() => {
    document.title = 'Issiqlik xaritasi'
  }, [])
  return (
    <TerminalLayout
      title="Issiqlik xaritasi"
      watch={{
        title: 'Bozor',
        content: (
          <Suspense fallback={<Skeleton shape="block" height="12rem" />}>
            <TerminalMarketWatch />
          </Suspense>
        ),
      }}
      canvas={{
        title: 'Mahsulotlar',
        subject: 'rang: oxirgi taqqoslanadigan o‘zgarish',
        content: (
          <Suspense fallback={<Skeleton shape="block" height="22rem" />}>
            <MarketHeatmap />
          </Suspense>
        ),
      }}
      dock={{
        title: 'Hududlar xaritasi',
        content: (
          <Suspense fallback={<Skeleton shape="block" height="14rem" />}>
            <TerminalMapPanel />
          </Suspense>
        ),
      }}
      inspector={{
        title: 'Eng ko‘p o‘zgarganlar',
        content: (
          <Suspense fallback={null}>
            <TerminalTopMovers />
          </Suspense>
        ),
      }}
    />
  )
}
