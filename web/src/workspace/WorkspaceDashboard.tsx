/**
 * Body of the workspace home (/ish), loaded lazily by WorkspaceHome so the design-system components and the panels
 * stay out of the index chunk. Two panels side by side, never merged: the observed market (monitoring, open sources)
 * and the market simulation (simulation_output), each with its own class badge.
 */
import { lazy, Suspense } from 'react'
import { Link, PageHeader, Skeleton } from '../design-system/components'
import { DataClassBadge } from '../features/shared/DataClassBadge'
import styles from './WorkspaceHome.module.css'

// Lazy as well: the simulation panel draws ECharts; the observed panel does not wait for it.
const SimulationPanel = lazy(() => import('../features/simulator/SimulationPanel').then((m) => ({ default: m.SimulationPanel })))

export interface WorkspaceDashboardProps {
  observed: boolean
  simulated: boolean
  canRun: boolean
}

export default function WorkspaceDashboard({ observed, simulated, canRun }: WorkspaceDashboardProps) {
  return (
    <div className={styles.page}>
      <PageHeader
        eyebrow="Ish stoli"
        title="Bozor holati"
        description="Chapda kuzatilgan ma’lumot, o‘ngda simulyatsiya. Ikkalasi alohida: simulyatsiya natijasi kuzatuv emas va kuzatilgan qatorlar bilan bir grafikda ko‘rsatilmaydi."
      />
      <div className={styles.grid}>
        {observed && <ObservedPanel />}
        {simulated && (
          <Suspense
            fallback={
              <div role="status" aria-label="Simulyatsiya paneli yuklanmoqda">
                <Skeleton shape="block" height="28rem" />
              </div>
            }
          >
            <SimulationPanel canRun={canRun} />
          </Suspense>
        )}
      </div>
    </div>
  )
}

/** Slot for the observed monitoring summary; until features/monitoring exports one, a link to the monitoring centre. */
function ObservedPanel() {
  return (
    <section className={styles.panel} aria-labelledby="dash-observed-title">
      <header className={styles.panelHead}>
        <h2 id="dash-observed-title" className={styles.title}>
          Kuzatilgan bozor
        </h2>
        <DataClassBadge value="observed_public" />
      </header>
      <p className={styles.text}>
        Kuzatilgan narxlar, uzex.uz birja natijalari va muhim tovarlar monitoring markazida: har bir qator manbasi, sanasi
        va bo‘shliqlari bilan.
      </p>
      <Link href="/monitoring" variant="standalone">
        Monitoring markazini ochish
      </Link>
    </section>
  )
}
