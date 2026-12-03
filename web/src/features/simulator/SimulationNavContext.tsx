/**
 * The simulation context for the workspace navigation (directive 10 §04, README decision 59). On the simulator routes
 * it says in words that the workspace is a simulation, not observation, and shows the real state of the run the page
 * shows: its id, status, simulated period (or, while it runs, the engine's simulated day, replicate and progress),
 * calibration and scenario. Every value is the simulation API's; nothing is shown before the server answers, and
 * progress appears only while the server reports it. Elsewhere it renders nothing and requests nothing.
 *
 * xray-web mounts it lazily in the sidebar: `lazy(() => import('../features/simulator/SimulationNavContext'))`.
 * Collapsed (the 56 px rail) it shows «SIM» with the full text for assistive technology and the tooltip
 * (`useSimulationNavText` from './navContext'). It reads the page's own queries (same keys), so it adds at most the
 * scenario's record. Each expanded line fits the 15rem rail at 12 px; the scenario name is last and clipped, whole in
 * its title. DemoBadge joins the label once demo runs (summary.data_origin "synthetic_demo") reach platform/v1.
 */
import { useLocation } from 'react-router'
import { formatDate, formatNumber } from '../../lib/format'
import { FORMULA_TITLE, NAV_SIM_LABEL, simulationNavText, simulatorRoute, useSimulationNavContext } from './navContext'
import styles from './SimulationNavContext.module.css'

export interface SimulationNavContextProps {
  /** the 56 px rail: «SIM» only, the full text for assistive technology and the tooltip */
  collapsed?: boolean
}

export function SimulationNavContext({ collapsed = false }: SimulationNavContextProps) {
  const { pathname, search } = useLocation()
  const route = simulatorRoute(pathname, search)
  const nav = useSimulationNavContext()
  if (!route) return null
  // Until the server answers, the label alone: it is true on every simulator route.
  const text = nav ? simulationNavText(nav) : `${NAV_SIM_LABEL}.`

  if (collapsed) {
    return (
      <p className={styles.compact} title={text}>
        <span aria-hidden="true">SIM</span>
        <span className={styles.visuallyHidden}>{text}</span>
      </p>
    )
  }

  const p = nav?.progress ?? null
  return (
    <div className={styles.context} role="group" aria-label="Simulyatsiya konteksti">
      <p className={styles.label}>{NAV_SIM_LABEL}</p>
      {nav?.kind === 'formula' && <p className={styles.line}>{FORMULA_TITLE}</p>}
      {nav?.kind === 'run' && nav.runId === null && <p className={styles.line}>Hisob tanlanmagan</p>}
      {nav?.kind === 'run' && nav.runId !== null && (
        <>
          <p className={styles.line}>
            <span className={styles.visuallyHidden}>Hisob </span>
            <span className={styles.mono} title={nav.runId}>
              {nav.runId.slice(0, 8)}
            </span>
            {' · '}
            {nav.status}
          </p>
          {p ? (
            <>
              {(p.date || (p.day !== null && p.horizon !== null)) && (
                <p className={styles.line}>
                  {p.date ? `Sana: ${formatDate(p.date)}` : `${formatNumber(p.day ?? 0)}/${formatNumber(p.horizon ?? 0)}-kun`}
                </p>
              )}
              <p className={styles.progressLine}>
                <progress className={styles.progress} max={1} value={p.fraction} aria-label="Hisob jarayoni" />
                <span>
                  {formatNumber(p.fraction * 100, 0)}%
                  {p.replicate !== null && p.replicates !== null && ` · ${p.replicate}/${p.replicates} rep.`}
                </span>
              </p>
            </>
          ) : (
            nav.period && <p className={styles.line}>{nav.period}</p>
          )}
          {nav.calibration && (
            <p className={styles.line} title={nav.calibrationFull ?? undefined}>
              {nav.calibration}
            </p>
          )}
          {nav.scenario && (
            <p className={styles.scenario} title={nav.scenario}>
              {nav.scenario}
            </p>
          )}
        </>
      )}
    </div>
  )
}

export default SimulationNavContext
