/**
 * /issiqlik, the heatmap mode of the terminal (directive 11 §12): one equal tile per product coloured by its observed
 * change (intl's TerminalMarketHeatmap over the market read model, following the terminal's market and region), the
 * compact market watch, the regional map (folded until a product is chosen) and the top movers, all over the one
 * terminal state. Every number comes from the services; this page only composes their panels.
 */
import { lazy, Suspense, useEffect } from 'react'
import { Skeleton } from '../../design-system/components'
import { TerminalLayout, useTerminalState } from '../../workspace/terminal'

// The terminal's heatmap follows the terminal's market and region (intl); the framed MarketHeatmap stays on /monitoring.
const TerminalMarketHeatmap = lazy(() => import('../intl/TerminalMarketHeatmap'))
const CompactWatch = lazy(() => import('../terminal/CompactWatch'))
const TerminalMapPanel = lazy(() => import('../local/spatial/TerminalMapPanel'))
const TerminalTopMovers = lazy(() => import('../ticker/TopMovers'))

export default function HeatmapTerminalPage() {
  const [state] = useTerminalState()
  useEffect(() => {
    document.title = 'Issiqlik xaritasi'
  }, [])
  return (
    <TerminalLayout
      title="Issiqlik xaritasi"
      watch={{
        title: 'Bozor kuzatuvi',
        content: (
          <Suspense fallback={<Skeleton shape="block" height="12rem" />}>
            <CompactWatch />
          </Suspense>
        ),
      }}
      canvas={{
        title: 'Mahsulotlar',
        subject: 'rang: oxirgi taqqoslanadigan o‘zgarish',
        content: (
          <Suspense fallback={<Skeleton shape="block" height="22rem" />}>
            <TerminalMarketHeatmap />
          </Suspense>
        ),
      }}
      dock={{
        title: 'Hududlar xaritasi',
        // The map follows a chosen product; until one is chosen it stays folded instead of an empty panel.
        subject: state.product_key ? undefined : 'mahsulot tanlanmagan',
        idle: !state.product_key,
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
