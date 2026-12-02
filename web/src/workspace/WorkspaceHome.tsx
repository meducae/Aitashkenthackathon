/**
 * /ish: the workspace home. A panel shows only with the permission the server enforces for its data; a user who may
 * read neither goes to the first area they may open (homeFor). The page body loads lazily (WorkspaceDashboard), so this
 * module, which the router imports eagerly, adds nothing heavy to the index chunk.
 */
import { lazy } from 'react'
import { Navigate } from 'react-router'
import { useAuth } from '../app/auth'
import { LazyPage } from '../features/shared/PageFallback'
import { homeFor } from './nav'

/** Observed monitoring data (GET /observations, /monitoring). */
const MONITORING_READ = 'market.read'
/** Simulation results (GET /simulation/runs and the run results): reads need market.read on the server. */
const SIMULATION_READ = 'market.read'

const WorkspaceDashboard = lazy(() => import('./WorkspaceDashboard'))

export function WorkspaceHome() {
  const { can } = useAuth()
  const observed = can(MONITORING_READ)
  const simulated = can(SIMULATION_READ)
  if (!observed && !simulated) return <Navigate to={homeFor(can)} replace />
  return (
    <LazyPage>
      <WorkspaceDashboard observed={observed} simulated={simulated} canRun={can('simulation.run')} />
    </LazyPage>
  )
}
