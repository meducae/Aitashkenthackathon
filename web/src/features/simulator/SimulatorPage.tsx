/**
 * Bozor simulyatori (/simulyator, /simulyator/:runId): the market simulation laboratory (directive 08 layout).
 * A narrow rail of runs; the run's headline result (final difference and consumer impact with their intervals); one
 * dominant panel that plays back the stored states beside the price-propagation path; the analysis bench below
 * (market response, consumer impact, calibration, detector evaluation, sensitivity). The scenario editor and the
 * region or agent inspector open on demand in drawers. Every number comes from the simulation API and sits on the
 * simulation surface with the words "Simulyatsiya natijasi — kuzatuv emas"; simulated values are never drawn with
 * observed ones.
 */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import { Badge, Button, EmptyState, ErrorState, Link, Notice, PageHeader, SegmentedControl, Select, Skeleton, Tabs } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { Drawer, Panel } from '../../design-system/layout'
import { formatDate, formatNumber } from '../../lib/format'
import { terminalHref, type Origin } from '../../workspace/terminal/state'
import { useTerminalState } from '../../workspace/terminal/useTerminalState'
import { NonObservedNotice } from '../shared/DataClassBadge'
import { useCalibrations, useCancelRun, useCompare, useConsumerImpact, useParameters, useRun, useRunResults, useRuns, useScenarios } from './api'
import { CalibrationPanel } from './CalibrationPanel'
import { EVALUATION_TAB, EvaluationPanel } from './EvaluationPanel'
import { ImpactPanel } from './ImpactPanel'
import { Inspector } from './Inspector'
import { ObservedVsSimulated } from './ObservedVsSimulated'
import {
  calibrationOf,
  calibrationStanding,
  DASHBOARD_PRODUCT,
  isEvaluationRun,
  pairRuns,
  parameterSetOf,
  pickPair,
  progressOf,
  RUN_STATUS_UZ,
  runProducts,
  runRegions,
  scenarioName,
  skippedSetOf,
  specFromScenario,
  type CalibrationStanding,
  type RunPair,
} from './model'
import { Figure, RunStatusBadge, SimLabel } from './parts'
import { Playback } from './Playback'
import { agentShocks, prefillFromSearch, type AgentPrefill } from './priceScenario'
import { ResponseCharts } from './ResponseCharts'
import { RunList } from './RunList'
import { PRICE_SCENARIO_READY } from './routes'
import { ScenarioEditor, type EditorPhase } from './ScenarioEditor'
import { GuideMascot, SimulationGuide } from './SimulationGuide'
import { SensitivityPanel } from './SensitivityPanel'
import type { Freq, RunList as Run, Scenario, ScenarioSpecIn } from './types'
import styles from './Simulator.module.css'

/** The one-month price scenario's path segment (routes.tsx). */
const ONE_MONTH_SLUG = 'bir-oylik'

export default function SimulatorPage() {
  const { runId: pathRun } = useParams()
  const [search] = useSearchParams()
  // Directive 11 (decision 62): the shown run is the terminal state's `run`, so it holds across the modes. A link to
  // /simulyator/:runId is read at once and rewritten to that key, keeping the other keys.
  const [terminal, updateTerminal] = useTerminalState()
  // The one-month page's path, where that page is not routed (PRICE_SCENARIO_READY = false), is no run.
  const legacyRun = pathRun === ONE_MONTH_SLUG ? undefined : pathRun
  const runId = terminal.run ?? legacyRun
  const prefill = prefillFromSearch(search)
  const navigate = useNavigate()
  useEffect(() => {
    if (pathRun === undefined) return
    const next = new URLSearchParams(search)
    if (pathRun !== ONE_MONTH_SLUG) next.set('run', pathRun)
    const query = next.toString()
    void navigate({ pathname: '/simulyator', search: query ? `?${query}` : '' }, { replace: true })
  }, [pathRun, search, navigate])
  const { can } = useAuth()
  const canRun = can('simulation.run')
  const runs = useRuns()
  const scenarios = useScenarios()
  const calibrations = useCalibrations()
  const parameters = useParameters()
  const cancel = useCancelRun()
  // A link from the one-month scenario opens the editor with its changes filled in, also when it arrives while the
  // page is open.
  const prefillKey = prefill ? search.toString() : null
  const [editorOpen, setEditorOpen] = useState(prefillKey !== null)
  const [seenPrefill, setSeenPrefill] = useState(prefillKey)
  if (prefillKey !== seenPrefill) {
    setSeenPrefill(prefillKey)
    if (prefillKey !== null) setEditorOpen(true)
  }
  // A draft survives closing the drawer until its run starts: the editor reports it, the page keeps it on close.
  const [editorPhase, setEditorPhase] = useState<EditorPhase>('editing')
  const latestDraft = useRef<{ key: string; spec: ScenarioSpecIn } | null>(null)
  const [drafts, setDrafts] = useState<Record<string, ScenarioSpecIn>>({})
  const openEditor = (open: boolean) => {
    const last = latestDraft.current
    if (!open && last) setDrafts((d) => ({ ...d, [last.key]: last.spec }))
    setEditorOpen(open)
  }

  // A selection is a new history entry carrying the terminal state; the analysis it opens is simulated.
  const select = (id: string) => void navigate(terminalHref('/simulyator', terminal, { run: id, origin: 'simulated' }))
  const editor = (key: string, initial: ScenarioSpecIn) => (
    <ScenarioEditor
      key={key}
      initial={drafts[key] ?? initial}
      onDraft={(spec) => {
        latestDraft.current = { key, spec }
      }}
      onPhase={setEditorPhase}
      onStarted={(id) => {
        latestDraft.current = null
        setDrafts((d) => {
          const rest = { ...d }
          delete rest[key]
          return rest
        })
        setEditorOpen(false)
        select(id)
      }}
    />
  )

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
      <Header
        editor={
          canRun ? (
            <Button variant="secondary" size="sm" onPress={() => openEditor(true)} aria-haspopup="dialog">
              Ssenariy muharriri
            </Button>
          ) : undefined
        }
      />
      <NonObservedNotice value="simulation_output" />
      {terminal.origin !== null && terminal.origin !== 'simulated' && (
        <OriginNotice origin={terminal.origin} onSimulated={() => updateTerminal({ origin: 'simulated' })} />
      )}
      {notFound && (
        <Notice tone="warning" live="off" title="Havoladagi hisob ro‘yxatda topilmadi">
          Eng so‘nggi tayyor hisob ko‘rsatilmoqda.
        </Notice>
      )}
      <div className={styles.lab}>
        <div className={styles.rail}>
          <Panel level="utility" title="Hisoblar" headingLevel={2}>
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
            {!canRun && <p className={styles.note}>Ssenariy uchun simulation.run ruxsati kerak.</p>}
          </Panel>
        </div>

        {selected ? (
          <RunView
            key={selected.scenario.id}
            pair={selected}
            scenario={scenario}
            scenarios={scenarios.data?.items ?? []}
            runs={items}
            canRun={canRun}
            calibrationList={calibrationList}
            parameters={parameters.data}
            mezon={!editorOpen}
          />
        ) : (
          <div className={styles.main}>
            <EmptyState
              icon="flask"
              title="Hali simulyatsiya hisobi yo‘q"
              description={canRun ? 'Ssenariy muharririda ssenariy tuzing va ishga tushiring.' : 'Hisobni simulation.run ruxsati bor tahlilchi boshlaydi.'}
              headingLevel={2}
            />
          </div>
        )}
      </div>

      {canRun && (
        <Drawer title="Ssenariy muharriri" isOpen={editorOpen} onOpenChange={openEditor} size="lg" icon={<Icon name="flask" />}>
          {editorOpen && (
            <div className={styles.stack}>
              <SimulationGuide phase={editorPhase} />
              {prefill && prefillKey ? (
                <>
                  <Notice tone="info" live="off" title="Bir oylik ssenariydan: taxminiy moslik">
                    USD importga, mahalliy xarajat ulgurji narx va tashishga berildi; natija formuladan farq qiladi.
                  </Notice>
                  {editor(`prefill:${prefillKey}`, prefilledSpec(prefill))}
                </>
              ) : scenario ? (
                editor(scenario.id, copyOf(scenario))
              ) : !selected || scenarios.isSuccess ? (
                // No run yet, or the run's scenario is not in the list: a blank scenario.
                editor('new', blankSpec())
              ) : scenarios.isError ? (
                <ErrorState description={problemMessage(scenarios.error)} onRetry={() => void scenarios.refetch()} headingLevel={3} />
              ) : (
                <Skeleton shape="block" height="12rem" />
              )}
            </div>
          )}
        </Drawer>
      )}
    </div>
  )
}

const ORIGIN_UZ: Record<Exclude<Origin, 'simulated'>, string> = {
  observed: 'kuzatilgan bozor',
  synthetic: 'namuna ma’lumot',
}

/** The link asks for another data origin: this mode shows the simulated market only, says so and substitutes nothing. */
function OriginNotice({ origin, onSimulated }: { origin: Exclude<Origin, 'simulated'>; onSimulated: () => void }) {
  return (
    <Notice tone="info" live="off" title={`Havoladagi manba — ${ORIGIN_UZ[origin]}: bu rejim faqat simulyatsiyani ko‘rsatadi`}>
      <span className={styles.actionsRow}>
        Ular bir tahlilda aralashtirilmaydi.
        <Button variant="tertiary" size="sm" onPress={onSimulated}>
          Simulyatsiyani tanlash
        </Button>
      </span>
    </Notice>
  )
}

function Header({ editor }: { editor?: ReactNode }) {
  const formula = PRICE_SCENARIO_READY || import.meta.env.DEV
  return (
    <PageHeader
      eyebrow="Laboratoriya"
      title="Bozor simulyatori"
      description="Ssenariy va bazaviy hisob: narx tarqalishi va iste’molchiga ta’sir. Prognoz emas."
      meta={<SimLabel />}
      actions={
        editor || formula ? (
          <span className={styles.actionsRow}>
            {editor}
            {formula && (
              <Link href="/simulyator/bir-oylik" variant="standalone">
                Bir oylik narx ssenariysi
              </Link>
            )}
          </span>
        ) : undefined
      }
    />
  )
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
  /** Mezon guides one place at a time: the editor drawer's hint while it is open, else a run's wait. */
  mezon: boolean
}

function RunView({ pair: listed, scenario, scenarios, runs, canRun, calibrationList, parameters, mezon }: RunViewProps) {
  const run = listed.scenario
  // The matched baseline may be older than the listed page (detector evaluations add many runs): read it by id.
  const missingBaseline = listed.baseline === null && run.paired_run_id ? run.paired_run_id : null
  const fetched = useRun(missingBaseline)
  const pair: RunPair = { scenario: run, baseline: listed.baseline ?? fetched.data ?? null }
  const baseline = baselineStateOf(pair, missingBaseline !== null && fetched.isPending, missingBaseline !== null && fetched.isError)
  // The scenario's own results show once it succeeded and its baseline has settled; the paired figures (difference,
  // consumer impact) need a succeeded baseline.
  const done = run.status === 'succeeded' && baseline !== 'loading' && baseline !== 'running'
  const products = runProducts(run)
  const [product, setProduct] = useState<string | null>(products[0] ?? null)
  const [freq, setFreq] = useState<Freq>('week')
  // Observed against baseline and scenario first: the run's result in context. A link may open another tab (page-local
  // key `tab`): the detector evaluations' link does.
  const [search] = useSearchParams()
  const [tab, setTab] = useState(() => (search.get('tab') === EVALUATION_TAB ? EVALUATION_TAB : 'observed'))
  const [inspecting, setInspecting] = useState(false)
  const baselineId = baseline === 'ready' && pair.baseline ? pair.baseline.id : null
  const runId = done ? run.id : null

  // One period for the playback and the response charts: weekly first (the lighter artefact); the day tables load only
  // when the analyst picks «Kunlik» (§17).
  const sRes = useRunResults(runId, freq)
  const bRes = useRunResults(done ? baselineId : null, freq)
  const cmp = useCompare(done ? baselineId : null, runId, freq)
  const impact = useConsumerImpact(done && baselineId ? run.id : null, 'total')
  const calibration = calibrationOf(run, calibrationList)
  const standing = calibrationStanding(run, calibration !== null)
  const name = scenario?.name ?? scenarioName(undefined, run)

  return (
    <section className={styles.main} aria-labelledby="sim-run-title">
      <header className={styles.runHeader}>
        <div className={styles.runTitle}>
          <h2 id="sim-run-title" className={styles.h2}>
            {name}
          </h2>
          <RunStatusBadge status={run.status} />
          {/* a detector evaluation's run: a synthetic test scenario with hidden ground truth (PRODUCT.md) */}
          {isEvaluationRun(run) && (
            <Badge tone="warning" icon="target" size="sm">
              Sintetik
            </Badge>
          )}
        </div>
        <span className={styles.actionsRow}>
          {products.length > 1 && (
            <Select label="Mahsulot" options={products.map((p) => ({ id: p, label: p }))} selectedKey={product} onSelectionChange={(k) => setProduct(String(k))} />
          )}
          {done && (
            <Button variant="secondary" size="sm" onPress={() => setInspecting(true)} aria-haspopup="dialog">
              Inspektor
            </Button>
          )}
        </span>
      </header>
      <RunMeta pair={pair} scenario={scenario} standing={standing} />
      <CalibrationNotice run={run} />

      {!done ? (
        <RunPending pair={pair} baseline={baseline} mezon={mezon} />
      ) : (
        <>
          {baselineId ? (
            <Panel level="secondary" simulated title="Natija" headingLevel={3}>
              <dl className={styles.summaryFigures}>
                <Figure source={cmp} name="final_period_diff_pct" signed />
                <Figure source={impact} name="per_unit_diff" />
                <Figure source={impact} name="fixed_basket_diff" />
              </dl>
            </Panel>
          ) : baseline === 'unreadable' ? (
            <ErrorState description={`Bazaviy hisob o‘qilmadi: ${problemMessage(fetched.error)}`} onRetry={() => void fetched.refetch()} headingLevel={3} />
          ) : (
            <p className={styles.note}>{NO_PAIRED[baseline]}: farq va iste’molchiga ta’sir hisoblanmaydi.</p>
          )}

          <Panel
            level="primary"
            simulated
            title="Hisoblangan holatlar"
            headingLevel={3}
            actions={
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
            }
          >
            {sRes.isError ? (
              <ErrorState description={problemMessage(sRes.error)} onRetry={() => void sRes.refetch()} headingLevel={3} />
            ) : sRes.data ? (
              <Playback
                key={`${run.id}:${product}:${freq}`}
                scenario={sRes.data}
                baseline={bRes.data ?? null}
                compare={cmp.data ?? null}
                product={product}
                freq={freq}
                startDate={scenario?.spec.start_date ?? null}
                shocks={scenario?.spec.shocks ?? []}
              />
            ) : (
              <Skeleton shape="block" height="22rem" />
            )}
          </Panel>

          <Panel level="secondary" title="Tahlil" headingLevel={3}>
            <Tabs
              label="Natija bo‘limlari"
              selectedKey={tab}
              onSelectionChange={setTab}
              items={[
                {
                  id: 'observed',
                  label: 'Kuzatilgan va hisoblangan',
                  content: (
                    <ObservedVsSimulated
                      run={run}
                      calibration={calibration}
                      standing={standing}
                      scenario={sRes.data}
                      baseline={baselineId ? (bRes.data ?? null) : null}
                      product={product}
                      freq={freq}
                    />
                  ),
                },
                {
                  id: 'response',
                  label: 'Bozor javobi',
                  content: (
                    <div className={styles.stackLg}>
                      {sRes.isError ? (
                        <ErrorState description={problemMessage(sRes.error)} onRetry={() => void sRes.refetch()} headingLevel={3} />
                      ) : sRes.data ? (
                        <ResponseCharts scenario={sRes.data} baseline={bRes.data ?? null} compare={cmp.data ?? null} product={product} />
                      ) : (
                        <Skeleton shape="block" height="20rem" />
                      )}
                      <Limitations notes={sRes.data?.quality?.limitations ?? []} />
                    </div>
                  ),
                },
                { id: 'impact', label: 'Iste’molchiga ta’sir', content: <ImpactPanel scenarioRunId={run.id} hasBaseline={baselineId !== null} /> },
                {
                  id: 'calibration',
                  label: 'Kalibrlash',
                  content: <CalibrationPanel calibration={calibration} parameters={parameters} runParameterSetId={parameterSetOf(run)} />,
                },
                { id: EVALUATION_TAB, label: 'Detektor baholash', content: <EvaluationPanel scenarioId={run.scenario_id} canRun={canRun} /> },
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
          </Panel>

          <Drawer title="Inspektor · simulyatsiya" isOpen={inspecting} onOpenChange={setInspecting} size="lg" icon={<Icon name="flask" />}>
            {inspecting && (
              <Inspector
                headless
                scenarioRun={run}
                baselineRun={baselineId ? pair.baseline : null}
                scenarioResults={sRes.data}
                baselineResults={bRes.data}
                product={product}
                regions={runRegions(run)}
                assumptions={scenario?.validation?.assumptions ?? []}
              />
            )}
          </Drawer>
        </>
      )}
    </section>
  )
}

const PARAMETERS_UZ: Record<CalibrationStanding, string> = {
  assumptions: 'Boshlang‘ich farazlar',
  admissible: 'Kalibrlangan to‘plam',
  stale: 'Kalibrlangan to‘plam · eskirgan',
  inadmissible: 'Kalibrlangan to‘plam · manbasi yo‘q',
  unchecked: 'Kalibrlangan to‘plam · tekshirilmagan',
}

/**
 * A run whose calibration no longer holds on the current snapshot, or that skipped the active set for that reason, says
 * so in the server's words (decision 13): its results are never presented as the calibrated twin.
 */
function CalibrationNotice({ run }: { run: Run }) {
  const verdict = run.calibration_admissibility
  if (verdict && verdict.status !== 'admissible') {
    return (
      <Notice tone="warning" live="off" title={verdict.label_uz}>
        {verdict.note_uz ?? verdict.problems[0]?.reason_uz ?? 'Natija kalibrlash paytidagi manba qatorlariga tayanadi.'}
      </Notice>
    )
  }
  const skipped = skippedSetOf(run)
  if (!skipped) return null
  return (
    <Notice tone="info" live="off" title="Faol to‘plam ishlatilmadi: hisob boshlang‘ich farazlar bilan">
      {skipped.note_uz ?? skipped.label_uz}
    </Notice>
  )
}

/** The run's settings in one line: seed, horizon, population, replicates, parameters, baseline and the artefact. */
function RunMeta({ pair, scenario, standing }: { pair: RunPair; scenario: Scenario | undefined; standing: CalibrationStanding }) {
  const run = pair.scenario
  const skipped = standing === 'assumptions' ? skippedSetOf(run) : null
  const items: [string, ReactNode][] = [
    ['Urug‘', <span key="seed" className={styles.mono}>{run.seed}</span>],
    ['Gorizont', `${formatNumber(run.horizon_days)} kun${scenario ? `, ${formatDate(scenario.spec.start_date)} dan` : ''}`],
    ['Virtual agentlar', `${formatNumber(run.n_agents)} · ${formatNumber(runRegions(run).length)} hudud`],
    ['Replikatsiyalar', formatNumber(run.replicates)],
    ['Parametrlar', skipped ? 'Boshlang‘ich farazlar (faol to‘plam ishlatilmadi)' : PARAMETERS_UZ[standing]],
    ['Bazaviy hisob', baselineLabel(pair)],
    [
      'Artefakt',
      run.artifact_sha256 ? (
        <span key="artifact" className={styles.mono} title={`${run.artifact_sha256} · ${run.engine_version}`}>
          {run.artifact_sha256.slice(0, 12)}
        </span>
      ) : (
        '–'
      ),
    ],
  ]
  return (
    <dl className={styles.runSettings}>
      {items.map(([term, value]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

type BaselineState = 'none' | 'loading' | 'unreadable' | 'running' | 'ready' | 'failed' | 'cancelled'

/** Where the run's matched baseline stands: the paired figures need a succeeded one, the scenario's own results do not. */
function baselineStateOf(pair: RunPair, reading: boolean, unreadable: boolean): BaselineState {
  const b = pair.baseline
  if (b === null) return reading ? 'loading' : unreadable ? 'unreadable' : 'none'
  if (b.status === 'succeeded') return 'ready'
  if (b.status === 'failed' || b.status === 'cancelled') return b.status
  return 'running'
}

const NO_PAIRED: Partial<Record<BaselineState, string>> = {
  none: 'Bazaviy hisob yo‘q',
  failed: 'Bazaviy hisob xato bilan tugadi',
  cancelled: 'Bazaviy hisob bekor qilindi',
}

function baselineLabel(pair: RunPair): string {
  const b = pair.baseline
  if (b === null) return pair.scenario.paired_run_id ? 'Juftlangan' : 'Yo‘q'
  return b.status === 'succeeded' ? 'Juftlangan (bir xil tasodifiy sonlar)' : `Juftlangan · ${RUN_STATUS_UZ[b.status].toLowerCase()}`
}

function RunPending({ pair, baseline, mezon }: { pair: RunPair; baseline: BaselineState; mezon: boolean }) {
  const run = pair.scenario
  if (run.status === 'failed' || run.status === 'cancelled') {
    return (
      <Notice tone={run.status === 'failed' ? 'critical' : 'info'} live="off" title={run.status === 'failed' ? 'Hisob xato bilan tugadi' : 'Hisob bekor qilindi'}>
        {run.error ? JSON.stringify(run.error) : 'Natija saqlanmadi.'}
      </Notice>
    )
  }
  // The baseline is being read by id: nothing to report yet.
  if (baseline === 'loading') return <Skeleton shape="block" height="22rem" />
  // The scenario computes, or it is done and its baseline still computes: report the one still running.
  const scenarioDone = run.status === 'succeeded'
  const fraction = progressOf(scenarioDone && pair.baseline ? pair.baseline : run)
  // Mezon presents while the run's results arrive (the simulation guide); never beside the charts that follow.
  return (
    <div className={`${styles.pending} ${styles.guide}`} role="status" aria-live="polite">
      {mezon && <GuideMascot state="presenting" />}
      <div className={styles.guideText}>
        <p>
          {scenarioDone ? 'Ssenariy tayyor; bazaviy hisob hisoblanmoqda.' : 'Hisoblanmoqda: ssenariy va bazaviy hisob bir xil tasodifiy sonlar bilan.'}
          {fraction !== null && ` ${formatNumber(fraction * 100, 0)}%`}
        </p>
        <progress max={1} value={fraction ?? undefined} className={styles.progress} aria-label="Hisob jarayoni" />
      </div>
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
