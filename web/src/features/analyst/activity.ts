/**
 * The analyst's activity phases (directive 15 §18): each label names a real backend operation, derived only from the
 * run's own events. A tool's phase comes from what its service does; while blocks arrive, the server is checking each
 * one against the stored results before it is shown; between the last tool and the first block the answer is being
 * composed. No percentage, no estimate and no model reasoning is shown. Pure; no I/O.
 */
import { type LiveRun, isActive } from './model'

export type Phase = 'data' | 'prices' | 'factors' | 'evidence' | 'scenario' | 'results'

export const PHASE_LABELS: Record<Phase, string> = {
  data: 'Ma’lumot olinmoqda',
  prices: 'Narxlar hisoblanmoqda',
  factors: 'Iqtisodiy omillar tekshirilmoqda',
  evidence: 'Dalillar baholanmoqda',
  scenario: 'Ssenariy hisoblanmoqda',
  results: 'Natijalar tayyorlanmoqda',
}

// What each tool's service does (server/src/xray/modules/analyst/tools.py). A tool not listed reads data.
const TOOL_PHASE: Readonly<Record<string, Phase>> = {
  detect_price_anomalies: 'prices',
  detect_structural_changes: 'prices',
  analyze_price_synchronization: 'prices',
  compare_district_prices: 'prices',
  get_price_increase_episodes: 'prices',
  get_monitoring_signals: 'prices',
  calculate_consumer_impact: 'prices',
  get_economic_factor_series: 'factors',
  explain_price_change: 'factors',
  get_simulation_results: 'scenario',
  compare_simulation_runs: 'scenario',
  simulate_price_scenario: 'scenario',
}

export function toolPhase(tool: string): Phase {
  return TOOL_PHASE[tool] ?? 'data'
}

/** The phase the live run is in now; null before the first tool (the request is on its way) and after the run. */
export function runPhase(run: LiveRun): Phase | null {
  if (!isActive(run)) return null
  const running = [...run.tools].reverse().find((t) => t.status === 'running')
  if (running) return toolPhase(running.tool)
  if (run.blocks.length > 0) return 'evidence'
  if (run.tools.length > 0) return 'results'
  return null
}
