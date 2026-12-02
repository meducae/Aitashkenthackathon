/**
 * "Bozor simulyatsiyasi" panel of the workspace home (/ish): the latest calibrated sugar-market run, producers and the
 * exchange → distribution → retail → consumers. Price paths (baseline against scenario), the chain at the last stored
 * week, consumer impact and the calibration targets with their observed sources. Everything is simulation_output and is
 * labelled so; the observed monitoring summary sits beside this panel and is never mixed into it. Without a calibrated
 * run the panel says how one is made; it never shows a placeholder number.
 */
import { useMemo } from 'react'
import { problemMessage } from '../../api/client'
import { Disclosure, EmptyState, ErrorState, Link, Skeleton } from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import { useCalibratedRuns, useCalibrationRun, useCalibrations, useCompare, useConsumerImpact, useRunResults, useScenario } from './api'
import { CalibrationEstimates, CalibrationTargetList } from './CalibrationPanel'
import { ImpactFacts } from './ImpactPanel'
import {
  calibrationEstimates,
  calibrationOf,
  calibrationTargets,
  DASHBOARD_PRODUCT,
  factOf,
  latestCalibratedRun,
  pairDescriptor,
  parameterLabel,
  periodsOf,
  sideBySide,
  summaryOf,
  tableOf,
  type RunPair,
} from './model'
import { SimChart, SimLabel } from './parts'
import { PriceChain } from './Playback'
import styles from './Simulator.module.css'

export function SimulationPanel({ canRun }: { canRun: boolean }) {
  const runs = useCalibratedRuns(DASHBOARD_PRODUCT)
  const calibrations = useCalibrations()
  const error = runs.error ?? calibrations.error
  const pair = useMemo(
    () => (runs.data && calibrations.data ? latestCalibratedRun(runs.data.items, calibrations.data.items, DASHBOARD_PRODUCT) : null),
    [runs.data, calibrations.data],
  )

  let body
  if (error) {
    body = (
      <ErrorState
        description={problemMessage(error)}
        onRetry={() => {
          void runs.refetch()
          void calibrations.refetch()
        }}
        headingLevel={3}
      />
    )
  } else if (!runs.data || !calibrations.data) {
    body = <Skeleton shape="block" height="24rem" />
  } else if (!pair) {
    body = <NoCalibratedRun canRun={canRun} />
  } else {
    body = <CalibratedRun pair={pair} calibrationFallback={calibrationOf(pair.scenario, calibrations.data.items)?.id ?? null} />
  }

  return (
    <section className={styles.panel} aria-labelledby="dash-sim-title">
      <header className={styles.panelHead}>
        <h2 id="dash-sim-title" className={styles.h2}>
          Bozor simulyatsiyasi
        </h2>
        <SimLabel />
      </header>
      {body}
    </section>
  )
}

function NoCalibratedRun({ canRun }: { canRun: boolean }) {
  return (
    <EmptyState
      icon="flask"
      headingLevel={3}
      title="Kalibrlangan shakar bozori hisobi hali yo‘q"
      description={
        <>
          Hisob uch qadamda tuziladi, hammasini simulation.run ruxsati bor foydalanuvchi bajaradi:
          <ol className={styles.steps}>
            <li>Kalibrlash: kuzatilgan shakar narxi (SIAT) va uzex.uz birja oralig‘idan parametrlar baholanadi.</li>
            <li>Ssenariy: ulgurji zarba hajmi kuzatilgan birja harakatidan olinadi.</li>
            <li>Hisob: ssenariy va bazaviy yo‘l bir xil urug‘ va bir xil tasodifiy sonlar bilan hisoblanadi.</li>
          </ol>
          Administrator buyrug‘i: <code className={styles.mono}>python -m xray.modules.simulation.showcase --user &lt;login&gt;</code>
        </>
      }
      action={canRun ? <Link href="/simulyator">Simulyatorni ochish</Link> : undefined}
    />
  )
}

interface Stress {
  pct?: number
  from?: string
  to?: string
  trading_days?: number
  /** the published price bound the rise was measured on (session/simulation 9d001e8) */
  bound?: 'range_min' | 'range_max' | string
  dataset_id?: string
}

const BOUND_UZ: Record<string, string> = { range_max: 'maksimal narxi', range_min: 'minimal narxi' }

function CalibratedRun({ pair, calibrationFallback }: { pair: RunPair; calibrationFallback: string | null }) {
  const run = pair.scenario
  const baselineId = pair.baseline?.id ?? null
  const summary = summaryOf(run)
  const stress = (summary.stress ?? null) as Stress | null
  const observedStress = stress && typeof stress.pct === 'number' && stress.pct > 0 ? stress : null
  // Without an observed exchange stress the showcase uses a labelled assumption: show the scenario's own shock and note.
  const scenarioQ = useScenario(observedStress ? null : run.scenario_id)
  const assumedShock = scenarioQ.data?.spec.shocks?.find((s) => s.target === 'wholesale_price' && typeof s.value === 'number')
  const unit = typeof summary.unit === 'string' ? summary.unit : null
  const calibrationId = typeof summary.calibration_run_id === 'string' ? summary.calibration_run_id : calibrationFallback

  const sWeek = useRunResults(run.id, 'week')
  const bWeek = useRunResults(baselineId, 'week')
  const cmp = useCompare(baselineId, run.id, 'week')
  const impact = useConsumerImpact(baselineId ? run.id : null, 'total')
  const calibration = useCalibrationRun(calibrationId)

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
  const lastPeriod = periodsOf(sPaths, DASHBOARD_PRODUCT).at(-1) ?? null
  const finalDiff = factOf(cmp.data, 'final_period_diff_pct')
  const failed = calibrationEstimates(calibration.data ?? null).filter((e) => e.consistent === false || Boolean(e.rejected?.length))

  return (
    <div className={styles.stackLg}>
      <p className={styles.note}>
        Kalibrlangan virtual shakar bozori: ishlab chiqaruvchilar va UZEX → distribyutsiya → chakana V-agentlar →
        iste’molchilar. {formatNumber(run.n_agents)} virtual agent, {formatNumber(run.replicates)} replikatsiya, urug‘{' '}
        <span className={styles.mono}>{run.seed}</span>
        {typeof summary.snapshot_id === 'string' && (
          <>
            , snapshot <span className={styles.mono}>{summary.snapshot_id}</span>
          </>
        )}
        . Prognoz emas.
      </p>
      {observedStress ? (
        <p className={styles.note}>
          Ssenariy: ulgurji narx zarbasi +{formatNumber(observedStress.pct ?? 0, 2)}%. Hajmi kuzatilgan:{' '}
          {observedStress.bound
            ? `uzex.uz shakar sotuvchisining e’lon qilingan ${BOUND_UZ[observedStress.bound] ?? observedStress.bound}`
            : 'uzex.uz shakar narx oralig‘i'}{' '}
          bo‘yicha {formatNumber(observedStress.trading_days ?? 0)} savdo kunidagi eng katta o‘sish
          {observedStress.from && observedStress.to
            ? ` (${formatDate(observedStress.from.slice(0, 10))} – ${formatDate(observedStress.to.slice(0, 10))})`
            : ''}
          {observedStress.dataset_id ? `, manba ${observedStress.dataset_id}` : ''}.
        </p>
      ) : assumedShock && typeof assumedShock.value === 'number' ? (
        <p className={styles.note}>
          Ssenariy: ulgurji narx zarbasi {assumedShock.value > 0 ? '+' : ''}
          {formatNumber(assumedShock.value, 2)}%, {formatNumber(assumedShock.start_day)}-kundan. Hajmi kuzatilmagan:
          ssenariy farazi{assumedShock.note ? ` (${assumedShock.note})` : ''}.
        </p>
      ) : null}
      {finalDiff && typeof finalDiff.value === 'number' && (
        <p className={styles.diffLine}>
          <strong>
            {finalDiff.label_uz}: {finalDiff.value > 0 ? '+' : ''}
            {formatNumber(finalDiff.value, 2)}%
          </strong>
          {finalDiff.note && <span className={styles.muted}>{finalDiff.note}</span>}
        </p>
      )}

      {sWeek.isError ? (
        <ErrorState description={problemMessage(sWeek.error)} onRetry={() => void sWeek.refetch()} headingLevel={3} />
      ) : sWeek.data && lastPeriod ? (
        <>
          <PriceChain scenario={sWeek.data} baseline={bWeek.data ?? null} period={lastPeriod} product={DASHBOARD_PRODUCT} />
          {price && (
            <SimChart
              table={price}
              height={260}
              descriptor={pairDescriptor(price, 'price_wavg', {
                title: `Shakar: o‘rtacha chakana narx${unit ? `, ${unit}` : ''} (haftalik)`,
                yLabel: unit ?? 'Narx',
                lo: 'price_wavg_lo',
                hi: 'price_wavg_hi',
              })}
            />
          )}
        </>
      ) : (
        <Skeleton shape="block" height="18rem" />
      )}

      <div className={styles.stack}>
        <h3 className={styles.h3}>Iste’molchiga ta’sir</h3>
        {impact.isError ? (
          <ErrorState description={problemMessage(impact.error)} onRetry={() => void impact.refetch()} headingLevel={3} />
        ) : impact.data ? (
          <ImpactFacts result={impact.data} compact />
        ) : baselineId ? (
          <Skeleton shape="block" height="6rem" />
        ) : (
          <p className={styles.muted}>Bazaviy hisob yo‘q: ta’sir hisoblanmaydi.</p>
        )}
      </div>

      <div className={styles.stack}>
        <h3 className={styles.h3}>Kalibrlash maqsadlari</h3>
        {calibration.isError ? (
          <ErrorState description={problemMessage(calibration.error)} onRetry={() => void calibration.refetch()} headingLevel={3} />
        ) : calibration.data ? (
          <>
            <CalibrationTargetList
              targets={calibrationTargets(calibration.data)}
              label="Kalibrlash maqsadlari: kuzatilgan manba, sinf va oyna"
            />
            {failed.length > 0 && (
              <p className={styles.note}>
                Mustaqil tekshiruv oynasida mos kelmadi: {failed.map((e) => parameterLabel(e.parameter)).join(', ')}.
              </p>
            )}
            <Disclosure title="Baholar va tekshiruv oynasi" headingLevel={4}>
              <div className={styles.stack}>
                <CalibrationEstimates estimates={calibrationEstimates(calibration.data)} layout="stacked" />
                <h5 className={styles.h3}>Mustaqil tekshiruv oynasi</h5>
                <CalibrationTargetList targets={calibrationTargets(calibration.data, 'validation')} label="Mustaqil tekshiruv oynasi maqsadlari" />
              </div>
            </Disclosure>
            {((calibration.data.results as { notes_uz?: string[] }).notes_uz ?? []).map((n) => (
              <p key={n} className={styles.note}>
                {n}
              </p>
            ))}
          </>
        ) : calibrationId ? (
          <Skeleton shape="block" height="8rem" />
        ) : null}
      </div>

      <Link href={`/simulyator/${run.id}`} variant="standalone">
        Simulyatorda ochish: ijro, hudud va agentlar
      </Link>
    </div>
  )
}
