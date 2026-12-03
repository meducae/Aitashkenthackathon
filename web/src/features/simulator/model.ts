/**
 * Pure helpers of the simulation laboratory screens: pairing runs, finding the calibrated run, reading result tables by
 * column name and joining two runs' tables for one chart. Nothing here computes a model value: every number returned
 * is a cell of a server result, moved or relabelled, never derived.
 */
import type { ChartDescriptor } from '../../api/generated/contracts'
import { formatNumber } from '../../lib/format'
import type {
  Admissibility,
  AnalyticResult,
  SimObservation,
  CalibrationRun,
  DetectorEvaluation,
  Freq,
  ParameterSet,
  ResultColumn,
  ResultTable,
  RunList,
  Scenario,
  ScenarioSpecIn,
  ShockChannel,
  ShockSpec,
  ShockTarget,
  ShockUnit,
} from './types'

/** The label every simulation chart and panel carries (data class simulation_output). */
export const SIM_LABEL = 'Simulyatsiya natijasi — kuzatuv emas'

/** Product key of the calibrated sugar market on the dashboard (modules/simulation/showcase.py PRODUCT_KEY). */
export const DASHBOARD_PRODUCT = 'shakar'

// ------------------------------------------------------------------------------------------------ result tables

export function tableOf(result: AnalyticResult | undefined, name: string): ResultTable | undefined {
  return result?.tables?.find((t) => t.name === name)
}

export function colIdx(table: ResultTable, name: string): number {
  return table.columns.findIndex((c) => c.name === name)
}

export function columnOf(table: ResultTable, name: string): ResultColumn | undefined {
  return table.columns.find((c) => c.name === name)
}

/** A cell by column name; null when the column or the value is missing. */
export function cellOf(table: ResultTable, row: unknown[], name: string): unknown {
  const i = colIdx(table, name)
  return i < 0 ? null : (row[i] ?? null)
}

export function numOf(table: ResultTable, row: unknown[], name: string): number | null {
  const v = cellOf(table, row, name)
  if (v === null || v === undefined || v === '') return null
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : null
}

export function factOf(result: AnalyticResult | undefined, name: string) {
  return result?.facts?.find((f) => f.name === name)
}

/** Rows of one product (tables keyed by product_key; a table without the column is returned whole). */
export function rowsFor(table: ResultTable, product: string | null): unknown[][] {
  const i = colIdx(table, 'product_key')
  if (i < 0 || product === null) return table.rows
  return table.rows.filter((r) => r[i] === product)
}

export function productsOf(table: ResultTable | undefined): string[] {
  if (!table) return []
  const i = colIdx(table, 'product_key')
  if (i < 0) return []
  return [...new Set(table.rows.map((r) => String(r[i])))]
}

/** Sorted distinct values of the period column: the stored computed states, nothing in between. */
export function periodsOf(table: ResultTable | undefined, product: string | null = null): string[] {
  if (!table) return []
  const i = colIdx(table, 'period')
  if (i < 0) return []
  return [...new Set(rowsFor(table, product).map((r) => String(r[i])))].sort()
}

export function rowAt(table: ResultTable | undefined, period: string, product: string | null = null): unknown[] | undefined {
  if (!table) return undefined
  const i = colIdx(table, 'period')
  return rowsFor(table, product).find((r) => String(r[i]) === period)
}

/**
 * One table with the baseline and the scenario side by side for one chart: each run keeps its own series and its own
 * replicate interval (never one series mixing the two runs). Values are copied unchanged; a period missing in either
 * run stays null. Without a baseline the table holds the scenario's columns only.
 */
export function sideBySide(
  baseline: ResultTable | null,
  scenario: ResultTable,
  product: string | null,
  measures: { name: string; lo?: string; hi?: string }[],
): ResultTable {
  const periods = [...new Set([...periodsOf(baseline ?? undefined, product), ...periodsOf(scenario, product)])].sort()
  const columns: ResultColumn[] = [{ ...(columnOf(scenario, 'period') as ResultColumn), name: 'period' }]
  const pick: { table: ResultTable; source: string; name: string }[] = []
  const runs = [
    [baseline, 'b', 'bazaviy'],
    [scenario, 's', 'ssenariy'],
  ] as const
  for (const [table, suffix, label] of runs) {
    if (!table) continue
    for (const m of measures) {
      for (const source of [m.name, m.lo, m.hi]) {
        if (!source) continue
        const col = columnOf(table, source)
        if (!col) continue
        const name = `${source}_${suffix}`
        columns.push({ ...col, name, label_uz: `${col.label_uz} (${label})` })
        pick.push({ table, source, name })
      }
    }
  }
  const rows = periods.map((p) => [
    p,
    ...pick.map(({ table, source }) => {
      const row = rowAt(table, p, product)
      return row ? (cellOf(table, row, source) ?? null) : null
    }),
  ])
  return { name: `${scenario.name}_pair`, title_uz: scenario.title_uz, columns, rows, row_count: rows.length }
}

/** chart.v1 line descriptor for the joined baseline/scenario table, each run with its own interval band. */
export function pairDescriptor(
  table: ResultTable,
  measure: string,
  opts: { title: string; yLabel: string; lo?: string; hi?: string; marker?: { x: string; label: string } | null },
): ChartDescriptor {
  const series = (['b', 's'] as const)
    .filter((s) => colIdx(table, `${measure}_${s}`) >= 0)
    .map((s) => ({
      y_column: `${measure}_${s}`,
      label: s === 'b' ? 'Bazaviy' : 'Ssenariy',
      kind: 'line' as const,
      // Both paths are computed; the scenario's is the simulation's own role (dashed, the simulation colour).
      role: s === 'b' ? ('control' as const) : ('scenario' as const),
      band:
        opts.lo && opts.hi && colIdx(table, `${opts.lo}_${s}`) >= 0 && colIdx(table, `${opts.hi}_${s}`) >= 0
          ? ([`${opts.lo}_${s}`, `${opts.hi}_${s}`] as [string, string])
          : null,
    }))
  return {
    protocol_version: 'chart.v1',
    chart_type: 'line',
    title: opts.title,
    description: SIM_LABEL,
    query_result_id: table.name,
    table: table.name,
    x_axis: { column: 'period', label: null, scale: 'time' },
    y_axes: [{ column: series[0]?.y_column ?? measure, label: opts.yLabel, zero_based: false }],
    series: series as ChartDescriptor['series'],
    annotations: opts.marker ? [{ kind: 'vline', x: opts.marker.x, label: opts.marker.label, severity: 'info' }] : [],
  }
}

// ------------------------------------------------------------------------------------------------------ runs

export interface RunPair {
  scenario: RunList
  baseline: RunList | null
}

export const RUN_STATUS_UZ: Record<RunList['status'], string> = {
  queued: 'Navbatda',
  running: 'Hisoblanmoqda',
  succeeded: 'Tayyor',
  failed: 'Xato',
  cancelled: 'Bekor qilingan',
}

export function summaryOf(run: RunList): Record<string, unknown> {
  return (run.summary ?? {}) as Record<string, unknown>
}

export function runProducts(run: RunList): string[] {
  const p = summaryOf(run).products
  return Array.isArray(p) ? p.map(String) : []
}

export function runRegions(run: RunList): string[] {
  const p = summaryOf(run).regions
  return Array.isArray(p) ? p.map(String) : []
}

export function parameterSetOf(run: RunList): string | null {
  const id = summaryOf(run).parameter_set_id
  return typeof id === 'string' ? id : null
}

/** Runs created by a detector evaluation job (a derived seed per run); listed apart from the analyst's own runs. */
export function isEvaluationRun(run: RunList): boolean {
  return typeof summaryOf(run).evaluation_job_id === 'string'
}

/** Scenario runs with their matched baseline, newest first. */
export function pairRuns(runs: readonly RunList[]): RunPair[] {
  const byId = new Map(runs.map((r) => [r.id, r]))
  return runs
    .filter((r) => r.role === 'scenario')
    .map((scenario) => ({ scenario, baseline: scenario.paired_run_id ? (byId.get(scenario.paired_run_id) ?? null) : null }))
    .sort((a, b) => b.scenario.created_at.localeCompare(a.scenario.created_at))
}

export function isDone(pair: RunPair): boolean {
  return pair.scenario.status === 'succeeded' && (pair.baseline === null || pair.baseline.status === 'succeeded')
}

/** Parameter sets written by calibration runs (every plausible variant, not only the activated one). */
export function calibratedSetIds(calibrations: readonly CalibrationRun[]): Set<string> {
  const ids = new Set<string>()
  for (const c of calibrations) {
    if (c.status !== 'succeeded') continue
    if (c.output_parameter_set_id) ids.add(c.output_parameter_set_id)
    const sets = (c.results as { parameter_sets?: { parameter_set_id?: string }[] }).parameter_sets ?? []
    for (const s of sets) if (s.parameter_set_id) ids.add(s.parameter_set_id)
  }
  return ids
}

/** The calibration run that produced the parameter set a run recorded at creation. */
export function calibrationOf(run: RunList, calibrations: readonly CalibrationRun[]): CalibrationRun | null {
  const set = parameterSetOf(run)
  if (!set) return null
  return calibrations.find((c) => c.status === 'succeeded' && calibratedSetIds([c]).has(set)) ?? null
}

/**
 * A run's calibration on the current snapshot (decision 13): the server's verdict (xray-simulation 7c53df5) when it sent
 * one. A run on a calibrated set without a verdict is unchecked, never shown as calibrated.
 */
export type CalibrationStanding = 'assumptions' | Admissibility['status'] | 'unchecked'

export function calibrationStanding(run: RunList, onCalibratedSet: boolean): CalibrationStanding {
  const verdict = run.calibration_admissibility?.status
  if (verdict) return verdict
  return onCalibratedSet ? 'unchecked' : 'assumptions'
}

/** The empty state when no admissible calibrated run is current (the server's EMPTY_STATE_UZ). */
export const NO_CURRENT_UZ = 'Joriy kalibrlangan hisob yo‘q'

/** The server's note may open with that empty state's own title (decision 13): a panel says it once. */
export function withoutTitle(note: string | null | undefined): string | null {
  if (!note) return null
  if (!note.startsWith(NO_CURRENT_UZ)) return note
  const rest = note.slice(NO_CURRENT_UZ.length).replace(/^[\s:;.,—–-]+/, '')
  return rest ? rest.charAt(0).toUpperCase() + rest.slice(1) : null
}

/** The standing in a run's facts line. */
export const STANDING_UZ: Record<CalibrationStanding, string> = {
  assumptions: 'farazlar',
  admissible: 'kalibrlangan',
  stale: 'eskirgan kalibrlash',
  inadmissible: 'kalibrlash manbasi yo‘q',
  unchecked: 'kalibrlash tekshirilmagan',
}

/** The active set a run did not use because its calibration no longer held (summary.active_set_skipped). */
export interface SkippedSet {
  status: string
  label_uz: string
  note_uz: string | null
}

export function skippedSetOf(run: RunList): SkippedSet | null {
  const s = summaryOf(run).active_set_skipped
  if (!s || typeof s !== 'object') return null
  const { status, label_uz, note_uz } = s as Record<string, unknown>
  if (typeof label_uz !== 'string') return null
  return { status: typeof status === 'string' ? status : '', label_uz, note_uz: typeof note_uz === 'string' ? note_uz : null }
}

/** A pair computed with this parameter set: the scenario recorded it, and the baseline too when it records one. */
export function pairOnSet(pair: RunPair, setId: string): boolean {
  const baselineSet = pair.baseline ? parameterSetOf(pair.baseline) : null
  return parameterSetOf(pair.scenario) === setId && (baselineSet === null || baselineSet === setId)
}

/** The pair named in the URL (scenario or baseline id), else the newest finished run of the analyst, else the newest.
 * The lab and its navigation context pick the same run with it. */
export function pickPair(pairs: RunPair[], runId: string | undefined): RunPair | null {
  if (runId) {
    const hit = pairs.find((p) => p.scenario.id === runId || p.baseline?.id === runId)
    if (hit) return hit
  }
  // Without a run in the link: the calibrated showcase first (its calibration admissible on the current snapshot), then
  // the newest finished run, then the newest.
  const showcase = pairs.find(
    (p) => isDone(p) && !isEvaluationRun(p.scenario) && typeof summaryOf(p.scenario).showcase === 'string' && p.scenario.calibration_admissibility?.status === 'admissible',
  )
  return showcase ?? pairs.find((p) => isDone(p) && !isEvaluationRun(p.scenario)) ?? pairs[0] ?? null
}

/** Where the current calibrated run stands (directive 09 §12): the run itself, or why there is none. */
export type CurrentRun =
  | { kind: 'current'; pair: RunPair }
  /** the active set did not come from a calibration (the registry defaults, or a set without a calibration run) */
  | { kind: 'not_calibrated'; latest: RunPair | null }
  /** finished calibrated pairs exist, but none on the active set among those searched: the newest is only a link */
  | { kind: 'superseded'; latest: RunPair; searched: number; complete: boolean }
  | { kind: 'no_run'; searched: number; complete: boolean }

/**
 * The current calibrated run of a product: the newest finished, paired, analyst-started run (not a detector-evaluation
 * run) whose parameter set is the active set, when that set came from a calibration. `runs` is newest first (the
 * server's order); `complete` says whether they are all the calibrated runs there are (else the search stopped early
 * and a reason says how many were searched). An older run is never presented as current.
 */
export function currentCalibratedRun(
  runs: readonly RunList[],
  active: Pick<ParameterSet, 'id' | 'calibration_run_id'>,
  product: string,
  complete = true,
): CurrentRun {
  const pairs = pairRuns(runs).filter(
    (p) => isDone(p) && p.baseline !== null && !isEvaluationRun(p.scenario) && runProducts(p.scenario).includes(product),
  )
  const latest = pairs[0] ?? null
  if (!active.id || !active.calibration_run_id) return { kind: 'not_calibrated', latest }
  const setId = active.id
  const current = pairs.find((p) => pairOnSet(p, setId))
  if (current) return { kind: 'current', pair: current }
  return latest
    ? { kind: 'superseded', latest, searched: runs.length, complete }
    : { kind: 'no_run', searched: runs.length, complete }
}

export function scenarioName(scenarios: readonly Scenario[] | undefined, run: RunList): string {
  return scenarios?.find((s) => s.id === run.scenario_id)?.name ?? `Ssenariy ${run.scenario_id.slice(0, 8)}`
}

export function progressOf(run: RunList): number | null {
  const f = run.progress?.fraction
  return typeof f === 'number' ? f : null
}

// ------------------------------------------------------------------------------------------------ calibration

export interface CalibrationTarget {
  name: string
  status: string
  value: number | null
  se: number | null
  n: number
  unit: string
  dataset_ids: string[]
  data_classes: string[]
  sources: string[]
  reason: string | null
  window: { start: string; end: string } | null
}

export function calibrationTargets(run: CalibrationRun | null, which: 'calibration' | 'validation' = 'calibration'): CalibrationTarget[] {
  const list = (run?.targets as Record<string, unknown> | undefined)?.[which]
  return Array.isArray(list) ? (list as CalibrationTarget[]) : []
}

export interface CalibrationEstimate {
  target: string
  parameter: string
  estimate: number | null
  z: number | null
  consistent: boolean | null
  /** price-level estimates: the observed month and value in the source's unit */
  as_of?: string | null
  /** set when the estimate failed validation and was kept out of the parameter sets ("validation_failed: …") */
  rejected?: string[] | null
  observed?: number | null
  observed_unit?: string | null
}

export function calibrationEstimates(run: CalibrationRun | null): CalibrationEstimate[] {
  const list = (run?.results as Record<string, unknown> | undefined)?.estimates
  return Array.isArray(list) ? (list as CalibrationEstimate[]) : []
}

export const TARGET_UZ: Record<string, string> = {
  monthly_price_growth: 'Oylik narx o‘sishi',
  seasonal_amplitude: 'Mavsumiy amplituda',
  exchange_daily_moves: 'Birjadagi kunlik o‘zgarishlar',
  usd_uzs_path: 'USD/UZS yo‘li',
  district_dispersion: 'Tumanlararo tarqoqlik',
}

/** A calibration target's name in Uzbek; a price-level target is `price_level:<observed dataset>`. */
export function targetLabel(name: string): string {
  if (name.startsWith('price_level:')) return `Narx darajasi (${name.slice('price_level:'.length)})`
  return TARGET_UZ[name] ?? name
}

const PARAMETER_UZ: Record<string, string> = {
  inflation_annual_pct: 'Yillik inflyatsiya, %',
  seasonal_amplitude_pct: 'Mavsumiy amplituda, %',
  seasonal_peak_day_of_year: 'Mavsumiy cho‘qqi kuni',
  wholesale_change_prob_daily: 'Ulgurji narx o‘zgarishi ehtimoli, kunlik',
  wholesale_change_sd_pct: 'Ulgurji o‘zgarish hajmi (SD), %',
  markup_sd: 'Ustama tarqoqligi',
  procurement_sd: 'Xarid tannarxi tarqoqligi',
}

/** An estimated parameter's name in Uzbek; `price_level:<product>` is the product's calibrated price level. */
export function parameterLabel(name: string): string {
  if (name.startsWith('price_level:')) return `Narx darajasi: ${name.slice('price_level:'.length)}`
  return PARAMETER_UZ[name] ?? name
}

export const IDENTIFIABILITY_UZ: Record<string, string> = {
  directly_observed: 'Bevosita kuzatilgan',
  estimated_from_data: 'Ma’lumotdan baholangan',
  borrowed_from_research: 'Tadqiqotdan olingan',
  scenario_assumption: 'Ssenariy farazi',
  unidentified: 'Aniqlanmaydigan',
}

// ------------------------------------------------------------------------------------------- detector evaluation

export interface Ratio {
  numerator: number
  denominator: number
  value: number | null
}

export interface PooledMetrics {
  samples?: number
  precision_at_5?: Ratio
  recall_at_20?: Ratio
  event_precision?: Ratio
  event_recall?: Ratio
  false_cards?: Ratio & { by_mechanism?: Record<string, number> }
  /** false cards raised while a common economic shock moved every seller */
  false_during_common_shock?: Ratio
  detection_delay_days?: { n: number; median: number | null }
  cards?: number
  targets?: number
}

/** The pooled scenario and baseline metrics of the first (or only) sweep value of one evaluation row. */
export function evaluationMetrics(e: DetectorEvaluation): { value: unknown; scenario: PooledMetrics; baseline: PooledMetrics }[] {
  const byValue = (e.metrics as { by_value?: { value: unknown; scenario: PooledMetrics; baseline: PooledMetrics }[] }).by_value
  return Array.isArray(byValue) ? byValue : []
}

export function evaluationsFor(evaluations: readonly DetectorEvaluation[], scenarioId: string): DetectorEvaluation[] {
  return evaluations.filter((e) => (e.params as { scenario_id?: string }).scenario_id === scenarioId)
}

export const DETECTOR_UZ: Record<string, string> = {
  daily_surveillance: 'Kunlik kuzatuv qoidalari',
  exchange_weekly_sync: 'Birja: haftalik sinxronlik',
  retail_daily_sync: 'Chakana: kunlik sinxronlik',
  naive_comovement: 'Oddiy birga harakat (taqqoslash uchun)',
}

// ------------------------------------------------------------------------------------------------ scenario editor

export const TARGET_LABEL_UZ: Record<ShockTarget, string> = {
  usd_uzs: 'USD/UZS kursi',
  inflation: 'Inflyatsiya sur’ati',
  wholesale_price: 'Ulgurji narx',
  offered_supply: 'Taklif etilgan hajm',
  import_cost: 'Import narxi',
  fuel_transport: 'Yoqilg‘i va transport',
  tax_tariff: 'Soliq va boj',
  seasonal_demand: 'Mavsumiy talab',
  local_demand: 'Mahalliy talab',
  competitor_entry: 'Yangi raqobatchi',
  competitor_exit: 'Raqobatchi yopilishi',
  pricing_behavior: 'Narx belgilash xulqi',
}

export const UNIT_LABEL_UZ: Record<ShockUnit, string> = {
  percent_change: '% o‘zgarish',
  percentage_points: 'foiz punkti',
  absolute: 'mutlaq qiymat',
  count: 'soni',
  trajectory: 'yo‘l (kunlar bo‘yicha)',
}

export const CHANNEL_LABEL_UZ: Record<ShockChannel, string> = {
  fx_pass_through: 'Import komponenti orqali',
  costs: 'Xarajatlar orqali',
  wholesale: 'Ichki ulgurji komponent',
  supply: 'Zaxirani to‘ldirish quvvati',
  demand: 'Talab orqali',
  structure: 'Faol agentlar tarkibi',
  behavior: 'Narx siyosati',
}

/**
 * Units and channels the editor offers per target, as in modules/simulation/units.py. Only an input aid: the server's
 * validation report decides, and its causal graph is shown with every saved scenario.
 */
export const SHOCK_OPTIONS: Record<ShockTarget, { units: ShockUnit[]; channels: ShockChannel[]; productScoped: boolean }> = {
  usd_uzs: { units: ['percent_change', 'absolute'], channels: ['fx_pass_through'], productScoped: false },
  inflation: { units: ['percentage_points'], channels: ['costs', 'demand'], productScoped: false },
  wholesale_price: { units: ['percent_change'], channels: ['wholesale'], productScoped: true },
  offered_supply: { units: ['percent_change'], channels: ['supply'], productScoped: true },
  import_cost: { units: ['percent_change'], channels: ['costs'], productScoped: true },
  fuel_transport: { units: ['percent_change'], channels: ['costs'], productScoped: false },
  tax_tariff: { units: ['percentage_points'], channels: ['costs'], productScoped: true },
  seasonal_demand: { units: ['percent_change'], channels: ['demand'], productScoped: true },
  local_demand: { units: ['percent_change'], channels: ['demand'], productScoped: true },
  competitor_entry: { units: ['count'], channels: ['structure'], productScoped: false },
  competitor_exit: { units: ['count'], channels: ['structure'], productScoped: false },
  pricing_behavior: { units: ['absolute', 'percentage_points'], channels: ['behavior'], productScoped: false },
}

export const STRATEGY_UZ: Record<string, string> = {
  partial_adjustment: 'Qisman moslashish',
  central_chain: 'Markaziy tarmoq narxi',
  price_leader: 'Narx yetakchisi',
  follower: 'Ergashuvchi',
  promotional: 'Aksiyali',
}

/** A new shock for a target with its first allowed unit and channel. */
export function newShock(target: ShockTarget, startDay: number, products: string[]): ShockSpec {
  const o = SHOCK_OPTIONS[target]
  return {
    target,
    unit: o.units[0],
    value: null,
    start_day: startDay,
    end_day: null,
    product_keys: o.productScoped ? [...products] : [],
    regions: [],
    channel: o.channels[0],
    trajectory: [],
  }
}

/** The editable spec of a stored scenario (its evaluation mechanisms included), with a new name. */
export function specFromScenario(s: Scenario): ScenarioSpecIn {
  return { ...structuredClone(s.spec), evaluation: s.evaluation ? structuredClone(s.evaluation) : null }
}

/** Day index of a date within a run (day 0 = start date); used to place shock markers on the time axis. */
/**
 * The scenario's shocks in force during one stored period: a day of the day table, or the Monday-labelled week of the
 * week table (results.py `_period`), where a shock counts when it overlaps any day of that week. Shock days are artifact
 * day indices from the scenario's start date.
 */
export function shocksActiveIn<S extends { start_day: number; end_day?: number | null }>(
  shocks: readonly S[],
  startDate: string,
  period: string,
  freq: Freq,
): S[] {
  const last = freq === 'week' ? dayToDate(period, 6) : period
  return shocks.filter((s) => {
    const from = dayToDate(startDate, s.start_day)
    const to = s.end_day != null ? dayToDate(startDate, s.end_day) : null
    return from <= last && (to === null || to >= period)
  })
}

export function dayToDate(start: string, day: number): string {
  const d = new Date(`${start}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + day)
  return d.toISOString().slice(0, 10)
}

/**
 * One agent's stored observations in the baseline and the scenario run (same replicate, common random numbers) as one
 * table keyed by date. A day the observation model did not record stays empty: the chart shows the gap.
 */
export function agentPathTable(baseline: readonly SimObservation[], scenario: readonly SimObservation[]): ResultTable {
  const unit = (scenario[0] ?? baseline[0])?.price_unit_label ?? null
  const byDate = new Map<string, [number | null, number | null]>()
  for (const o of baseline) byDate.set(o.obs_date, [o.price_value, byDate.get(o.obs_date)?.[1] ?? null])
  for (const o of scenario) byDate.set(o.obs_date, [byDate.get(o.obs_date)?.[0] ?? null, o.price_value])
  const dates = [...byDate.keys()].sort()
  const col = (name: string, label: string): ResultColumn => ({ name, label_uz: label, type: 'number', role: 'measure', unit })
  return {
    name: 'agent_path',
    title_uz: 'Agent narxi',
    columns: [
      { name: 'period', label_uz: 'Sana', type: 'date', role: 'dimension', unit: null },
      col('price_value_b', 'Narx (bazaviy)'),
      col('price_value_s', 'Narx (ssenariy)'),
    ],
    rows: dates.map((d) => [d, ...(byDate.get(d) as [number | null, number | null])]),
    row_count: dates.length,
  }
}

/** Rows of a table restricted to one value of a column (e.g. one virtual region). */
export function whereEq(table: ResultTable, column: string, value: string): ResultTable {
  const i = colIdx(table, column)
  if (i < 0) return table
  const rows = table.rows.filter((r) => r[i] === value)
  return { ...table, rows, row_count: rows.length }
}

/** A value of a result column with its unit, as the server labelled it. */
export function formatCell(value: number | null | undefined, col: ResultColumn | undefined, decimals?: number): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '–'
  const unit = col?.unit ? ` ${col.unit}` : ''
  const d = decimals ?? (col?.unit === '%' ? 2 : Math.abs(value) < 10 ? 3 : 0)
  return `${formatNumber(value, d)}${unit}`
}

/** "lo … hi" of a replicate interval (2.5–97.5 percentile across replicates). */
export function formatInterval(lo: number | null, hi: number | null, col: ResultColumn | undefined, decimals?: number): string {
  if (lo === null || hi === null) return '–'
  return `${formatCell(lo, undefined, decimals ?? (col?.unit === '%' ? 2 : 0))} … ${formatCell(hi, col, decimals ?? (col?.unit === '%' ? 2 : 0))}`
}

// ---------------------------------------------------------------- sensitivity

export type ParamKey = 'adjustment_speed' | 'markup' | 'menu_cost_threshold_pct' | 'asymmetry' | 'elasticity'

const NAME = /^(.*) \[([a-z_]+)=(-?[0-9.]+)\]$/

/** The derived scenario name for one value; parsing it back lists the variants after a reload. */
export function variantName(base: string, param: ParamKey, value: number): string {
  const suffix = ` [${param}=${value}]`
  return `${base.slice(0, 160 - suffix.length)}${suffix}`
}

export function parseVariant(name: string): { base: string; param: string; value: number } | null {
  const m = NAME.exec(name)
  return m ? { base: m[1], param: m[2], value: Number(m[3]) } : null
}

/**
 * The observed series a run's calibration took its price level from (calibration/targets.py price_level): the monthly
 * average market price of the run's observed product, in the dataset the target cites. Null when the run names no
 * observed product or its calibration has no such target: nothing is guessed. The server keeps those targets under
 * `targets.levels` (calibration/service.py).
 */
export interface ObservedSource {
  dataset_id: string
  product_key: string
  price_type: 'average_market'
}

export function observedSourceOf(run: RunList, calibration: CalibrationRun | null): ObservedSource | null {
  const sources = summaryOf(run).observed_sources
  const key = sources && typeof sources === 'object' ? (sources as Record<string, unknown>).price_level : null
  if (typeof key !== 'string' || !calibration) return null
  const targets = (calibration.targets ?? {}) as Record<string, unknown>
  for (const split of ['levels', 'calibration', 'validation']) {
    const group = targets[split]
    const records = group && typeof group === 'object' ? Object.values(group as Record<string, unknown>) : []
    for (const record of records) {
      const r = (record ?? {}) as { name?: unknown; dataset_ids?: unknown }
      const dataset = Array.isArray(r.dataset_ids) ? r.dataset_ids[0] : null
      if (r.name === `price_level:${key}` && typeof dataset === 'string') return { dataset_id: dataset, product_key: key, price_type: 'average_market' }
    }
  }
  return null
}

/** A result table's column as dated points (a missing or non-finite value is a gap), for PriceChart. */
export function pointsOf(
  table: ResultTable | undefined,
  time: string,
  value: string,
  product: string | null = null,
): { time: string; value: number | null }[] {
  if (!table) return []
  const hasProduct = table.columns.some((c) => c.name === 'product_key')
  return table.rows
    .filter((row) => !product || !hasProduct || cellOf(table, row, 'product_key') === product)
    .map((row) => {
      const v = cellOf(table, row, value)
      const n = typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN
      return { time: String(cellOf(table, row, time)).slice(0, 10), value: Number.isFinite(n) ? n : null }
    })
}
