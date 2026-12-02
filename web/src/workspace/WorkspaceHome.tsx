/**
 * /ish: the workspace home. Two panels side by side, never merged: the observed market (monitoring, open sources) and
 * the market simulation (simulation_output), each with its own class badge. A panel shows only with the permission the
 * server enforces for its data; a user with neither goes to the first area they may open (homeFor).
 */
import { lazy, Suspense } from 'react'
import { Navigate } from 'react-router'
import { useAuth } from '../app/auth'
import { Link, PageHeader, Skeleton } from '../design-system/components'
import { DataClassBadge } from '../features/shared/DataClassBadge'
import { homeFor } from './nav'
import styles from './WorkspaceHome.module.css'

/** Observed monitoring data (GET /observations, /monitoring). */
const MONITORING_READ = 'market.read'
/** Simulation results (GET /simulation/runs and the run results): reads need market.read on the server. */
const SIMULATION_READ = 'market.read'

// Lazy: the panel draws ECharts, which stays out of the index chunk.
const SimulationPanel = lazy(() => import('../features/simulator/SimulationPanel').then((m) => ({ default: m.SimulationPanel })))

export function WorkspaceHome() {
  const { can } = useAuth()
  const observed = can(MONITORING_READ)
  const simulated = can(SIMULATION_READ)
  if (!observed && !simulated) return <Navigate to={homeFor(can)} replace />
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
            <SimulationPanel canRun={can('simulation.run')} />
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
