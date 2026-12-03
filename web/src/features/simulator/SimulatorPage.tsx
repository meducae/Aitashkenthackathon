/**
 * Bozor simulyatori (/simulyator, /simulyator/:runId): the market simulation laboratory. Left: runs and the scenario
 * editor. Centre: playback of the stored daily states with the price-propagation chain, the market response (baseline
 * against scenario), consumer impact, calibration, detector evaluation and sensitivity. Right: a virtual region or agent
 * with its assumptions and uncertainty. Every number comes from the simulation API and is labelled
 * "Simulyatsiya natijasi — kuzatuv emas"; simulated values are never drawn with observed ones.
 */
import { useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import {
  DescriptionList,
  EmptyState,
  Link,
  ErrorState,
  Notice,
  PageHeader,
  Section,
  SegmentedControl,
  Select,
  Skeleton,
  Tabs,
} from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import { NonObservedNotice } from '../shared/DataClassBadge'
import {
  useCalibrations,
  useCancelRun,
  useCompare,
  useParameters,
  useRun,
  useRunResults,
  useRuns,
  useScenarios,
} from './api'
import { CalibrationPanel } from './CalibrationPanel'
import { EvaluationPanel } from './EvaluationPanel'
import { ImpactPanel } from './ImpactPanel'
import { Inspector } from './Inspector'
import {
  calibrationOf,
  DASHBOARD_PRODUCT,
  factOf,
  isDone,
  isEvaluationRun,
  pairRuns,
  parameterSetOf,
  progressOf,
  runProducts,
  runRegions,
  scenarioName,
  specFromScenario,
  type RunPair,
} from './model'
import { RunStatusBadge, SimLabel } from './parts'
import { Playback } from './Playback'
import { agentShocks, prefillFromSearch, type AgentPrefill } from './priceScenario'
import { ResponseCharts } from './ResponseCharts'
import { RunList } from './RunList'
import { PRICE_SCENARIO_READY } from './routes'
import { ScenarioEditor } from './ScenarioEditor'
import { SensitivityPanel } from './SensitivityPanel'
import type { Freq, RunList as Run, Scenario } from './types'
import styles from './Simulator.module.css'

export default function SimulatorPage() {
  const { runId } = useParams()
  const [search] = useSearchParams()
  const prefill = prefillFromSearch(search)
  const navigate = useNavigate()
  const { can } = useAuth()
  const canRun = can('simulation.run')
  const runs = useRuns()
  const scenarios = useScenarios()
  const calibrations = useCalibrations()
  const parameters = useParameters()
  const cancel = useCancelRun()

  const select = (id: string) => navigate(`/simulyator/${id}`)

  if (runs.isError) {
    return (
      <div className={styles.page}>
        <Header />
        <ErrorState description={problemMessage(runs.error)} onRetry={() => void runs.refetch()} />
      </div>
    )
  }
  if (!runs.data) {
    return (
      <div className={styles.page} role="status" aria-label="Simulyatsiya hisoblari yuklanmoqda">
        <Header />
        <Skeleton shape="block" height="28rem" />
      </div>
    )
  }

  const items = runs.data.items
  const pairs = pairRuns(items)
  const selected = pickPair(pairs, runId)
  const notFound = runId !== undefined && selected !== null && selected.scenario.id !== runId && selected.baseline?.id !== runId
  const scenario = selected ? scenarios.data?.items.find((s) => s.id === selected.scenario.scenario_id) : undefined
  const calibrationList = calibrations.data?.items ?? []

  return (
    <div className={styles.page}>
      <Header />
      <NonObservedNotice value="simulation_output" />
      {notFound && (
        <Notice tone="warning" live="off" title="Havoladagi hisob ro‘yxatda topilmadi">
          Eng so‘nggi tayyor hisob ko‘rsatilmoqda. Hisob o‘chirilgan bo‘lishi yoki so‘nggi {formatNumber(items.length)} ta
          hisobdan eskiroq bo‘lishi mumkin.
        </Notice>
      )}
      <div className={styles.layout}>
        <aside className={styles.left} aria-label="Hisoblar va ssenariy">
          <Section title="Hisoblar" level={2}>
            <RunList
              runs={items}
              scenarios={scenarios.data?.items}
              calibrations={calibrationList}
              selectedId={selected?.scenario.id ?? null}
              onSelect={select}
              onCancel={canRun ? (id) => cancel.mutate(id) : undefined}
              cancelling={cancel.isPending}
            />
            {cancel.isError && (
              <p className={styles.formError} role="alert">
                {problemMessage(cancel.error)}
              </p>
            )}
          </Section>
          {canRun ? (
            <Section title="Ssenariy muharriri" level={2} description={scenario ? `Asos: ${scenario.name}` : 'Yangi ssenariy'}>
              {prefill ? (
                <>
                  <Notice tone="info" live="off" title="Bir oylik ssenariydan: taxminiy moslik">
                    USD o‘zgarishi xaridning import qismiga, mahalliy xarajat ulgurji narx va tashish xarajatiga berildi.
                    Operatsion xarajat o‘zgarmaydi, ichki tuzatish o‘tkazilmaydi. Agent modeli o‘z virtual mahsulotlari
                    va agentlari bilan ishlaydi: kuzatuvdagi sotuvchilar va mahsulot unga o‘tmaydi. Narxni qisman
                    moslagani uchun natijasi formuladan farq qiladi.
                  </Notice>
                  <ScenarioEditor key={`prefill:${search.toString()}`} initial={prefilledSpec(prefill)} onStarted={select} />
                </>
              ) : scenario || !selected ? (
                <ScenarioEditor key={scenario?.id ?? 'new'} initial={scenario ? copyOf(scenario) : blankSpec()} onStarted={select} />
              ) : (
                <Skeleton shape="block" height="12rem" />
              )}
            </Section>
          ) : (
            <p className={styles.note}>Ssenariy tuzish va ishga tushirish uchun simulation.run ruxsati kerak.</p>
          )}
        </aside>

        {selected ? (
          <RunView key={selected.scenario.id} pair={selected} scenario={scenario} scenarios={scenarios.data?.items ?? []} runs={items} canRun={canRun} calibrationList={calibrationList} parameters={parameters.data} />
        ) : (
          <div className={styles.center}>
            <EmptyState
              icon="flask"
              title="Hali simulyatsiya hisobi yo‘q"
              description={
                canRun
                  ? 'Chapdagi muharrirda ssenariy tuzing, tekshiring va ishga tushiring: server ssenariy va unga juftlangan bazaviy hisobni bir xil urug‘ bilan hisoblaydi.'
                  : 'Hisob ishga tushirish uchun simulation.run ruxsati kerak. Ruxsati bor tahlilchi hisob yaratgach, natijalar shu yerda ko‘rinadi.'
              }
              headingLevel={2}
            />
          </div>
        )}
      </div>
    </div>
  )
}

function Header() {
  return (
    <PageHeader
      eyebrow="Laboratoriya"
      title="Bozor simulyatori"
      description="Ma’lumot bilan kalibrlangan virtual bozor: ssenariy, bazaviy yo‘l, narx tarqalishi, iste’molchiga ta’sir va detektorlarni baholash. Prognoz emas."
      meta={<SimLabel />}
      actions={
        PRICE_SCENARIO_READY || import.meta.env.DEV ? (
          <Link href="/simulyator/bir-oylik" variant="standalone">
            Bir oylik narx ssenariysi
          </Link>
        ) : undefined
      }
    />
  )
}

/** The pair named in the URL (scenario or baseline id), else the newest finished run of the analyst, else the newest. */
function pickPair(pairs: RunPair[], runId: string | undefined): RunPair | null {
  if (runId) {
    const hit = pairs.find((p) => p.scenario.id === runId || p.baseline?.id === runId)
    if (hit) return hit
  }
  return pairs.find((p) => isDone(p) && !isEvaluationRun(p.scenario)) ?? pairs[0] ?? null
}

function copyOf(s: Scenario) {
  const spec = specFromScenario(s)
  return { ...spec, name: spec.name.length <= 150 ? `${spec.name} (nusxa)` : spec.name }
}

/** A blank scenario with the one-month scenario's two common changes on the editor's own products. */
function prefilledSpec(prefill: AgentPrefill) {
  const spec = blankSpec()
  return { ...spec, name: prefill.name, shocks: agentShocks(prefill.fx, prefill.local, spec.products) }
}

function blankSpec() {
  return {
    spec_version: 'scenario.v1' as const,
    name: 'Yangi ssenariy',
    products: [DASHBOARD_PRODUCT],
    regions: ['virtual_1', 'virtual_2', 'virtual_3', 'virtual_4'],
    start_date: new Date().toISOString().slice(0, 10),
    horizon_days: 180,
    population: { owners: 30, branches_per_owner: [1], strategy_mix: { partial_adjustment: 1 } },
    shocks: [],
    seed: 20261202,
    replicates: 20,
  }
}

interface RunViewProps {
  pair: RunPair
  scenario: Scenario | undefined
  scenarios: Scenario[]
  runs: Run[]
  canRun: boolean
  calibrationList: NonNullable<ReturnType<typeof useCalibrations>['data']>['items']
  parameters: ReturnType<typeof useParameters>['data']
}

function RunView({ pair: listed, scenario, scenarios, runs, canRun, calibrationList, parameters }: RunViewProps) {
  const run = listed.scenario
  // The matched baseline may be older than the listed page (detector evaluations add many runs): read it by id.
  const missingBaseline = listed.baseline === null && run.paired_run_id ? run.paired_run_id : null
  const fetched = useRun(missingBaseline)
  const pair: RunPair = { scenario: run, baseline: listed.baseline ?? fetched.data ?? null }
  const baselinePending = missingBaseline !== null && fetched.isPending
  const done = isDone(pair) && !baselinePending
  const products = runProducts(run)
  const [product, setProduct] = useState<string | null>(products[0] ?? null)
  const [freq, setFreq] = useState<Freq>('week')
  const [tab, setTab] = useState('response')
  const baselineId = pair.baseline && pair.baseline.status === 'succeeded' ? pair.baseline.id : null
  const runId = done ? run.id : null

  // One period for the playback and the response charts: weekly first (the lighter artefact); the day tables load only
  // when the analyst picks «Kunlik» (§17).
  const sWeek = useRunResults(runId, freq)
  const bWeek = useRunResults(done ? baselineId : null, freq)
  const cmp = useCompare(done ? baselineId : null, runId, freq)
  const calibration = calibrationOf(run, calibrationList)
  const name = scenario?.name ?? scenarioName(undefined, run)

  return (
    <>
      <main className={styles.center} aria-labelledby="sim-run-title">
        <header className={styles.runHeader}>
          <div className={styles.runTitle}>
            <h2 id="sim-run-title" className={styles.h2}>
              {name}
            </h2>
            <RunStatusBadge status={run.status} />
          </div>
          {products.length > 1 && (
            <Select label="Mahsulot" options={products.map((p) => ({ id: p, label: p }))} selectedKey={product} onSelectionChange={(k) => setProduct(String(k))} />
          )}
        </header>
        <RunFacts pair={pair} scenario={scenario} calibrated={calibration !== null} finalDiff={factOf(cmp.data, 'final_period_diff_pct')} />

        {!done ? (
          <RunPending pair={pair} />
        ) : (
          <>
            <Section
              title="Hisoblangan holatlar: ijro"
              level={2}
              actions={
                <>
                  <SegmentedControl
                    label="Davr"
                    options={[
                      { id: 'week', label: 'Haftalik' },
                      { id: 'day', label: 'Kunlik' },
                    ]}
                    value={freq}
                    onChange={setFreq}
                    size="sm"
                  />
                  <SimLabel compact />
                </>
              }
            >
              {sWeek.isError ? (
                <ErrorState description={problemMessage(sWeek.error)} onRetry={() => void sWeek.refetch()} headingLevel={3} />
              ) : sWeek.data ? (
                <Playback
                  key={`${run.id}:${product}:${freq}`}
                  scenario={sWeek.data}
                  baseline={bWeek.data ?? null}
                  compare={cmp.data ?? null}
                  product={product}
                  freq={freq}
                  startDate={scenario?.spec.start_date ?? null}
                  shocks={scenario?.spec.shocks ?? []}
                />
              ) : (
                <Skeleton shape="block" height="22rem" />
              )}
            </Section>

            <Tabs
              label="Natija bo‘limlari"
              selectedKey={tab}
              onSelectionChange={setTab}
              items={[
                {
                  id: 'response',
                  label: 'Bozor javobi',
                  content: (
                    <div className={styles.stackLg}>
                      {sWeek.isError ? (
                        <ErrorState description={problemMessage(sWeek.error)} onRetry={() => void sWeek.refetch()} headingLevel={3} />
                      ) : sWeek.data ? (
                        <ResponseCharts scenario={sWeek.data} baseline={bWeek.data ?? null} compare={cmp.data ?? null} product={product} />
                      ) : (
                        <Skeleton shape="block" height="20rem" />
                      )}
                      <Limitations notes={sWeek.data?.quality?.limitations ?? []} />
                    </div>
                  ),
                },
                { id: 'impact', label: 'Iste’molchiga ta’sir', content: <ImpactPanel scenarioRunId={run.id} hasBaseline={baselineId !== null} /> },
                {
                  id: 'calibration',
                  label: 'Kalibrlash',
                  content: <CalibrationPanel calibration={calibration} parameters={parameters} runParameterSetId={parameterSetOf(run)} />,
                },
                { id: 'detectors', label: 'Detektor baholash', content: <EvaluationPanel scenarioId={run.scenario_id} canRun={canRun} /> },
                {
                  id: 'sensitivity',
                  label: 'Sezgirlik',
                  content: scenario ? (
                    <SensitivityPanel scenario={scenario} scenarios={scenarios} runs={runs} canRun={canRun} />
                  ) : (
                    <Skeleton shape="block" height="8rem" />
                  ),
                },
              ]}
            />
          </>
        )}
      </main>
      <aside className={styles.right} aria-label="Inspektor">
        {done ? (
          <Inspector
            scenarioRun={run}
            baselineRun={pair.baseline}
            scenarioResults={sWeek.data}
            baselineResults={bWeek.data}
            product={product}
            regions={runRegions(run)}
            assumptions={scenario?.validation?.assumptions ?? []}
          />
        ) : (
          <p className={styles.muted}>Inspektor hisob tugagach ochiladi.</p>
        )}
      </aside>
    </>
  )
}

function RunFacts({
  pair,
  scenario,
  calibrated,
  finalDiff,
}: {
  pair: RunPair
  scenario: Scenario | undefined
  calibrated: boolean
  finalDiff: ReturnType<typeof factOf>
}) {
  const run = pair.scenario
  const items = [
    { id: 'seed', term: 'Urug‘', description: <span className={styles.mono}>{run.seed}</span> },
    { id: 'horizon', term: 'Gorizont', description: `${formatNumber(run.horizon_days)} kun${scenario ? ` · ${formatDate(scenario.spec.start_date)} dan` : ''}` },
    { id: 'agents', term: 'Virtual agentlar', description: `${formatNumber(run.n_agents)} · ${formatNumber(runRegions(run).length)} hudud` },
    { id: 'replicates', term: 'Replikatsiyalar', description: formatNumber(run.replicates) },
    { id: 'params', term: 'Parametrlar', description: calibrated ? 'Kalibrlangan to‘plam' : 'Boshlang‘ich farazlar' },
    { id: 'baseline', term: 'Bazaviy hisob', description: pair.baseline ? 'Juftlangan (bir xil tasodifiy sonlar)' : 'Yo‘q' },
    ...(finalDiff && typeof finalDiff.value === 'number'
      ? [{ id: 'diff', term: finalDiff.label_uz, description: `${formatNumber(finalDiff.value, 2)}%`, note: finalDiff.note ?? undefined }]
      : []),
    {
      id: 'artifact',
      term: 'Artefakt',
      description: run.artifact_sha256 ? <span className={styles.mono}>{run.artifact_sha256.slice(0, 16)}</span> : '–',
      note: run.engine_version,
    },
  ]
  return <DescriptionList items={items} className={styles.runFactsList} />
}

function RunPending({ pair }: { pair: RunPair }) {
  const run = pair.scenario
  const fraction = progressOf(run)
  if (run.status === 'failed' || run.status === 'cancelled') {
    return (
      <Notice tone={run.status === 'failed' ? 'critical' : 'info'} live="off" title={run.status === 'failed' ? 'Hisob xato bilan tugadi' : 'Hisob bekor qilindi'}>
        {run.error ? JSON.stringify(run.error) : 'Natija saqlanmadi.'}
      </Notice>
    )
  }
  return (
    <div className={styles.pending} role="status" aria-live="polite">
      <p>
        Hisoblanmoqda: ssenariy va bazaviy hisob bir xil tasodifiy sonlar bilan.
        {fraction !== null && ` ${formatNumber(fraction * 100, 0)}%`}
      </p>
      <progress max={1} value={fraction ?? undefined} className={styles.progress} aria-label="Hisob jarayoni" />
    </div>
  )
}

function Limitations({ notes }: { notes: string[] }) {
  if (!notes.length) return null
  return (
    <ul className={styles.limitations}>
      {notes.map((n) => (
        <li key={n}>{n}</li>
      ))}
    </ul>
  )
}
