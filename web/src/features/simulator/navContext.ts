/**
 * State of the simulation context in the workspace navigation (directive 10 §04, README decision 59): which simulator
 * page the route is, and the real state of the run that page shows. Pure functions and hooks, apart from the component
 * (SimulationNavContext.tsx) so the rail's tooltip can read the text: `useSimulationNavText()`.
 */
import { matchPath, useLocation } from 'react-router'
import { parseTerminalState } from '../../workspace/terminal/state'
import { formatDate, formatNumber } from '../../lib/format'
import { useParameters, useRuns, useScenario } from './api'
import { dayToDate, pairRuns, parameterSetOf, pickPair, RUN_STATUS_UZ, summaryOf } from './model'
import { PRICE_SCENARIO_READY } from './routes'
import type { ParameterSet, RunList, Scenario } from './types'

export const NAV_SIM_LABEL = 'Simulyatsiya — kuzatuv emas'
export const FORMULA_TITLE = 'Bir oylik narx ssenariysi'

type Route = { kind: 'run'; runId?: string } | { kind: 'formula' }

/** Which simulator page the path is, as the router resolves it (the formula page only where it is routed). */
export function simulatorRoute(pathname: string, search = ''): Route | null {
  if ((PRICE_SCENARIO_READY || import.meta.env.DEV) && matchPath('/simulyator/bir-oylik', pathname)) return { kind: 'formula' }
  const one = matchPath('/simulyator/:runId', pathname)
  if (one) return { kind: 'run', runId: one.params.runId }
  if (!matchPath('/simulyator', pathname)) return null
  // Directive 11: the run is the terminal state's `run` key; a value that does not parse is dropped.
  const run = parseTerminalState(new URLSearchParams(search)).run
  return run ? { kind: 'run', runId: run } : { kind: 'run' }
}

export interface NavProgress {
  fraction: number
  /** the last simulated date the engine finished, when it reports a day and the scenario's start is known */
  date: string | null
  /** days the engine has finished in the current replicate (engine.py reports t + 1, so 1..horizon) */
  day: number | null
  horizon: number | null
  replicate: number | null
  replicates: number | null
}

/** The lines the context shows, each from the server; `null` where the server has not said. */
export interface SimulationNav {
  kind: 'run' | 'formula'
  runId: string | null
  status: string | null
  period: string | null
  progress: NavProgress | null
  calibration: string | null
  calibrationFull: string | null
  scenario: string | null
}

const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null)

/** The run's progress as the engine reported it (runs.py: stage, replicate, replicates, day, horizon_days, fraction). */
export function navProgress(run: RunList, startDate: string | null): NavProgress | null {
  if (run.status !== 'queued' && run.status !== 'running') return null
  const p = (run.progress ?? {}) as Record<string, unknown>
  const fraction = num(p.fraction)
  if (fraction === null) return null
  const day = num(p.day)
  return {
    fraction,
    day,
    horizon: num(p.horizon_days),
    // `day` counts finished days, so the last one computed is day index `day - 1` (artifact days run 0..T-1).
    date: day !== null && day >= 1 && startDate ? dayToDate(startDate, day - 1) : null,
    replicate: num(p.replicate),
    replicates: num(p.replicates),
  }
}

/** How the run's parameters stand against the active set: the server's ids compared, the set's name from the server. */
export function navCalibration(run: RunList, active: Pick<ParameterSet, 'id' | 'name' | 'calibration_run_id'> | null) {
  const set = parameterSetOf(run)
  const calibrated = typeof summaryOf(run).calibration_run_id === 'string'
  if (!set || !calibrated) return { short: 'Boshlang‘ich farazlar', full: 'Parametrlar: boshlang‘ich farazlar (kalibrlanmagan)' }
  // Decision 13: a calibration that no longer holds on the current snapshot is named as such, never as the calibrated set.
  const verdict = run.calibration_admissibility
  if (verdict && verdict.status !== 'admissible') {
    return { short: verdict.status === 'stale' ? 'Eskirgan kalibrlash' : 'Kalibrlash manbasi yo‘q', full: verdict.label_uz }
  }
  if (active?.id === set && active.calibration_run_id) return { short: 'Kalibrlangan to‘plam', full: `Kalibrlangan to‘plam: «${active.name}» (faol)` }
  if (!active) return { short: 'Kalibrlangan to‘plam', full: 'Kalibrlangan to‘plam' }
  return { short: 'Kalibrlangan (faol emas)', full: 'Kalibrlangan to‘plam, hozir faol emas' }
}

export function simulationNav(run: RunList | null, scenario: Scenario | undefined, active: ParameterSet | null): SimulationNav {
  if (!run) return { kind: 'run', runId: null, status: null, period: null, progress: null, calibration: null, calibrationFull: null, scenario: null }
  const start = scenario?.spec.start_date ?? null
  const calibration = navCalibration(run, active)
  return {
    kind: 'run',
    runId: run.id,
    status: RUN_STATUS_UZ[run.status],
    period: start && run.horizon_days > 0 ? `${formatDate(start)} – ${formatDate(dayToDate(start, run.horizon_days - 1))}` : null,
    progress: navProgress(run, start),
    calibration: calibration.short,
    calibrationFull: calibration.full,
    scenario: scenario?.name ?? null,
  }
}

/** The whole context as one sentence per line, for the tooltip and assistive technology. */
export function simulationNavText(nav: SimulationNav): string {
  if (nav.kind === 'formula') return `${NAV_SIM_LABEL}. ${FORMULA_TITLE}.`
  const parts = [NAV_SIM_LABEL]
  if (nav.runId) parts.push(`Hisob ${nav.runId}: ${nav.status}`)
  if (nav.progress) {
    const p = nav.progress
    parts.push(
      [
        `Bajarildi ${formatNumber(p.fraction * 100, 0)}%`,
        p.date ? `simulyatsiya sanasi ${formatDate(p.date)}` : p.day !== null && p.horizon !== null ? `${formatNumber(p.day)}/${formatNumber(p.horizon)}-kun` : null,
        p.replicate !== null && p.replicates !== null ? `replikatsiya ${p.replicate}/${p.replicates}` : null,
      ]
        .filter(Boolean)
        .join(', '),
    )
  } else if (nav.period) parts.push(`Simulyatsiya davri ${nav.period}`)
  if (nav.calibrationFull) parts.push(nav.calibrationFull)
  if (nav.scenario) parts.push(`Ssenariy: ${nav.scenario}`)
  if (!nav.runId) parts.push('Hisob tanlanmagan')
  return `${parts.join('. ')}.`
}

/** The context of the current route, or null outside the simulator. Hooks run always; requests only on its routes. */
export function useSimulationNavContext(): SimulationNav | null {
  const { pathname, search } = useLocation()
  const route = simulatorRoute(pathname, search)
  const onRuns = route?.kind === 'run'
  const runs = useRuns(200, onRuns)
  const active = useParameters(onRuns)
  const pair = onRuns && runs.data ? pickPair(pairRuns(runs.data.items), route.runId) : null
  const run = pair?.scenario ?? null
  const scenario = useScenario(run?.scenario_id ?? null)
  if (!route) return null
  if (route.kind === 'formula') {
    return { kind: 'formula', runId: null, status: null, period: null, progress: null, calibration: null, calibrationFull: null, scenario: FORMULA_TITLE }
  }
  if (!runs.data) return null
  return simulationNav(run, scenario.data, active.data ?? null)
}

export function useSimulationNavText(): string | null {
  const nav = useSimulationNavContext()
  return nav ? simulationNavText(nav) : null
}

