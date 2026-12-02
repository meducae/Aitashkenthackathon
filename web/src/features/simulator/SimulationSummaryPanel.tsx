/**
 * Compact summary of the current calibrated sugar-market simulation for the command center (README decision 35;
 * directive 09 §12). Current means: the newest finished, paired, analyst-started run whose parameter set is the active
 * set (GET /simulation/parameters), and that set came from a calibration. Otherwise the panel says «Joriy kalibrlangan
 * hisob yo‘q» with the reason and the next step: an older run's numbers are never shown as current. Every number is the
 * server's (results, compare, consumer impact, calibration targets) and is simulation output, labelled so; nothing
 * observed is drawn or listed here. It reads its own services and the viewer's permission, so the host passes only the
 * heading level. Lazy-importable on its own: `import('../simulator/SimulationSummaryPanel')`.
 */
import { useMemo } from 'react'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import { EmptyState, ErrorState, Link, Skeleton } from '../../design-system/components'
import { Panel } from '../../design-system/layout'
import { formatDate, formatNumber } from '../../lib/format'
import { useCalibrationRun, useCompare, useConsumerImpact, useCurrentCalibratedRun, useRunResults } from './api'
import {
  calibrationTargets,
  DASHBOARD_PRODUCT,
  factOf,
  formatCell,
  pairDescriptor,
  sideBySide,
  SIM_LABEL,
  summaryOf,
  tableOf,
  type CurrentRun,
  type RunPair,
} from './model'
import { SimChart } from './parts'
import type { AnalyticResult, ParameterSet } from './types'
import styles from './Simulator.module.css'

export interface SimulationSummaryPanelProps {
  /** The panel title's level in the host page's outline (h2 by default). The states inside are h3: the design system's
   * empty and error states go no deeper. */
  headingLevel?: 2 | 3
}

export const SUMMARY_TITLE = 'Simulyatsiya: joriy kalibrlangan ssenariy'

/** A secondary panel on the simulation surface (the violet tint and the visible «Simulyatsiya» tag), a region named by
 * its title; while the run is being found, a placeholder of the summary's own shape. */
export function SimulationSummaryPanel({ headingLevel = 2 }: SimulationSummaryPanelProps) {
  const { can } = useAuth()
  const canRun = can('simulation.run')
  const { active, state, error, retry } = useCurrentCalibratedRun(DASHBOARD_PRODUCT)

  let body
  if (error) {
    body = <ErrorState description={problemMessage(error)} onRetry={retry} headingLevel={3} />
  } else if (!state || !active) {
    body = <SummarySkeleton />
  } else if (state.kind === 'current') {
    body = <CurrentSummary pair={state.pair} calibrationRunId={active.calibration_run_id ?? null} />
  } else {
    body = <NoCurrentRun state={state} active={active} canRun={canRun} />
  }

  return (
    <Panel level="secondary" simulated title={SUMMARY_TITLE} headingLevel={headingLevel} meta={SIM_LABEL}>
      <div aria-busy={!error && !state ? true : undefined}>{body}</div>
    </Panel>
  )
}

/** The current summary's layout (meta line, four figures, the chart, the link) with nothing in it yet. */
function SummarySkeleton() {
  return (
    <div className={styles.stack} aria-hidden="true">
      <Skeleton shape="text" width="70%" />
      <div className={styles.summaryFigures}>
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={styles.fact}>
            <Skeleton shape="text" width="60%" />
            <Skeleton shape="text" width="40%" />
            <Skeleton shape="text" width="80%" />
          </div>
        ))}
      </div>
      <Skeleton shape="block" height="12.5rem" />
      <Skeleton shape="text" width="8rem" />
    </div>
  )
}

/** Why there is no current calibrated run, as plain facts; the next step; a superseded run only as a link. */
export function NoCurrentRun({
  state,
  active,
  canRun,
}: {
  state: Exclude<CurrentRun, { kind: 'current' }>
  active: ParameterSet
  canRun: boolean
}) {
  // A search cut short by its page limit says how far it looked instead of claiming no run exists.
  const searched =
    state.kind !== 'not_calibrated' && !state.complete ? `so‘nggi ${formatNumber(state.searched)} ta kalibrlangan hisob ichida ` : ''
  const reason =
    state.kind === 'not_calibrated'
      ? active.note_uz || `Faol parametrlar to‘plami «${active.name}» kalibrlashdan olinmagan.`
      : state.kind === 'superseded'
        ? `Oxirgi kalibrlangan hisob (${finishedOn(state.latest)}) boshqa parametrlar to‘plami bilan hisoblangan; ${searched}faol to‘plam «${active.name}» bilan juft hisob yo‘q.`
        : searched
          ? `S${searched.slice(1)}faol to‘plam «${active.name}» bilan yakunlangan juft hisob yo‘q.`
          : `Faol to‘plam «${active.name}» bilan yakunlangan juft hisob yo‘q.`
  const next =
    state.kind === 'not_calibrated'
      ? 'Keyingi qadam: kuzatilgan narxlar bo‘yicha kalibrlash va to‘plamni faollashtirish.'
      : 'Keyingi qadam: faol to‘plam bilan bazaviy va ssenariy hisobini bir xil urug‘ bilan boshlash.'
  const latest = state.kind === 'no_run' ? null : state.latest
  return (
    <EmptyState
      icon="flask"
      headingLevel={3}
      className={styles.summaryEmpty}
      title="Joriy kalibrlangan hisob yo‘q"
      description={
        <>
          {reason} {next}
          {!canRun && ' Buni simulation.run ruxsati bor foydalanuvchi bajaradi.'}
        </>
      }
      action={
        canRun || latest ? (
          <span className={styles.actionsRow}>
            {canRun && <Link href="/simulyator">Simulyatorni ochish</Link>}
            {latest && (
              <Link href={`/simulyator/${latest.scenario.id}`} variant="standalone">
                Oxirgi hisob (joriy emas)
              </Link>
            )}
          </span>
        ) : undefined
      }
    />
  )
}

function finishedOn(pair: RunPair): string {
  const at = pair.scenario.finished_at ?? pair.scenario.created_at
  return at ? formatDate(at.slice(0, 10)) : '–'
}

function CurrentSummary({ pair, calibrationRunId }: { pair: RunPair; calibrationRunId: string | null }) {
  const run = pair.scenario
  const baselineId = pair.baseline?.id ?? null
  const summary = summaryOf(run)
  const unit = typeof summary.unit === 'string' ? summary.unit : null
  const sWeek = useRunResults(run.id, 'week')
  const bWeek = useRunResults(baselineId, 'week')
  const cmp = useCompare(baselineId, run.id, 'week')
  const impact = useConsumerImpact(baselineId ? run.id : null, 'total')
  const calibration = useCalibrationRun(calibrationRunId)

  const sPaths = tableOf(sWeek.data, 'price_paths')
  const price = useMemo(
    () =>
      sPaths
        ? sideBySide(tableOf(bWeek.data, 'price_paths') ?? null, sPaths, DASHBOARD_PRODUCT, [
            { name: 'price_wavg', lo: 'price_wavg_lo', hi: 'price_wavg_hi' },
          ])
        : null,
    [sPaths, bWeek.data],
  )
  const targets = calibrationTargets(calibration.data ?? null)
  const based = targets.filter((t) => t.status === 'ok').length

  return (
    <div className={styles.stack}>
      <p className={styles.summaryMeta}>
        Shakar · {finishedOn(pair)} · {formatNumber(run.n_agents)} virtual agent · {formatNumber(run.replicates)} replikatsiya ·
        urug‘ <span className={styles.mono}>{run.seed}</span>
      </p>
      <dl className={styles.summaryFigures}>
        <Figure source={cmp} name="final_period_diff_pct" signed />
        <Figure source={impact} name="per_unit_diff" />
        <Figure source={impact} name="fixed_basket_diff" />
        <div className={styles.fact}>
          <dt>Kalibrlash maqsadlari</dt>
          <dd>
            {calibration.data ? (
              <>
                <strong className={styles.num}>
                  {formatNumber(based)} / {formatNumber(targets.length)}
                </strong>
                <span className={styles.factNote}>kuzatuvga tayangan; qolganida ma’lumot yetarli emas</span>
              </>
            ) : calibration.isError ? (
              <span className={styles.factNote}>{problemMessage(calibration.error)}</span>
            ) : (
              <Skeleton shape="text" width="6rem" />
            )}
          </dd>
        </div>
      </dl>
      {sWeek.isError ? (
        <ErrorState description={problemMessage(sWeek.error)} onRetry={() => void sWeek.refetch()} headingLevel={3} />
      ) : price ? (
        <SimChart
          table={price}
          height={200}
          descriptor={pairDescriptor(price, 'price_wavg', {
            title: `Shakar: o‘rtacha chakana narx${unit ? `, ${unit}` : ''} (haftalik, simulyatsiya)`,
            yLabel: unit ?? 'Narx',
            lo: 'price_wavg_lo',
            hi: 'price_wavg_hi',
          })}
        />
      ) : (
        <Skeleton shape="block" height="12.5rem" />
      )}
      <Link href={`/simulyator/${run.id}`} variant="standalone">
        Simulyatorda ochish
      </Link>
    </div>
  )
}

/** The figure's name before its answer arrives, or when the answer fails or lacks it (the server's own labels). */
const FIGURE_UZ = {
  final_period_diff_pct: 'Oxirgi davrdagi narx farqi',
  per_unit_diff: 'Bir birlikka o‘rtacha farq',
  fixed_basket_diff: 'Qat’iy savat farqi (jami)',
} as const

interface FigureSource {
  data: AnalyticResult | undefined
  isError: boolean
  error: unknown
}

/** One server fact: its label, value in its unit and the interval note the server wrote, unchanged. A failed or
 * incomplete answer keeps the figure's place and says so; it never disappears silently. */
function Figure({ source, name, signed = false }: { source: FigureSource; name: keyof typeof FIGURE_UZ; signed?: boolean }) {
  const f = factOf(source.data, name)
  const value = f && typeof f.value === 'number' ? f.value : null
  return (
    <div className={styles.fact}>
      <dt>{f?.label_uz ?? FIGURE_UZ[name]}</dt>
      <dd>
        {f ? (
          <>
            <strong className={styles.num}>
              {signed && value !== null && value > 0 ? '+' : ''}
              {formatCell(value, { unit: f.unit ?? null } as never, f.unit === '%' ? 2 : 0)}
            </strong>
            {f.note && <span className={styles.factNote}>{f.note}</span>}
          </>
        ) : source.isError ? (
          <span className={styles.factNote}>Olinmadi: {problemMessage(source.error)}</span>
        ) : source.data ? (
          <span className={styles.factNote}>Server javobida bu ko‘rsatkich yo‘q.</span>
        ) : (
          <Skeleton shape="text" width="6rem" />
        )}
      </dd>
    </div>
  )
}
