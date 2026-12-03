/**
 * Right-hand inspector: one virtual region or one virtual agent of the selected run, with the assumptions behind it
 * and its uncertainty. Regions and agents are virtual (V-codes, virtual_n); none is a real district or enterprise.
 */
import { AnimatePresence, motion } from 'motion/react'
import { useMemo, useState } from 'react'
import { problemMessage } from '../../api/client'
import { DescriptionList, ErrorState, Notice, SegmentedControl, Select, Skeleton, Table, type TableColumn } from '../../design-system/components'
import { EASE_STANDARD, motionS } from '../../design-system/motion'
import { formatDate, formatNumber } from '../../lib/format'
import { useAgents, useConsumerImpact, useObservations } from './api'
import {
  agentPathTable,
  cellOf,
  columnOf,
  formatCell,
  formatInterval,
  IDENTIFIABILITY_UZ,
  numOf,
  pairDescriptor,
  sideBySide,
  STRATEGY_UZ,
  tableOf,
  whereEq,
} from './model'
import { SimChart, SimLabel } from './parts'
import type { AgentFieldSource, AnalyticResult, RunList, SimAgent } from './types'
import styles from './Simulator.module.css'

type Mode = 'region' | 'agent'

export interface InspectorProps {
  scenarioRun: RunList
  baselineRun: RunList | null
  scenarioResults: AnalyticResult | undefined
  baselineResults: AnalyticResult | undefined
  product: string | null
  regions: string[]
  assumptions: { [k: string]: string | number | null }[]
  /** inside a drawer whose title already names the inspector and the simulation: no heading of its own */
  headless?: boolean
}

export function Inspector({ headless = false, ...props }: InspectorProps) {
  const [mode, setMode] = useState<Mode>('region')
  return (
    <section className={styles.inspector} {...(headless ? { 'aria-label': 'Inspektor' } : { 'aria-labelledby': 'sim-inspector-title' })}>
      {!headless && (
        <header className={styles.inspectorHead}>
          <h2 id="sim-inspector-title" className={styles.h2}>
            Inspektor
          </h2>
          <SimLabel compact />
        </header>
      )}
      <SegmentedControl
        label="Ko‘rinish"
        options={[
          { id: 'region', label: 'Hudud', icon: 'map-pin' },
          { id: 'agent', label: 'Agent', icon: 'store' },
        ]}
        value={mode}
        onChange={setMode}
        size="sm"
      />
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={mode}
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: motionS('panel'), ease: EASE_STANDARD }}
          className={styles.stack}
        >
          {mode === 'region' ? <RegionView {...props} /> : <AgentView {...props} />}
        </motion.div>
      </AnimatePresence>
      <Assumptions assumptions={props.assumptions} />
    </section>
  )
}

function RegionView({ scenarioRun, baselineRun, scenarioResults, baselineResults, product, regions }: InspectorProps) {
  const [region, setRegion] = useState<string | null>(null)
  const current = region ?? regions[0] ?? null
  const impact = useConsumerImpact(baselineRun ? scenarioRun.id : null, 'region')
  const sRegions = tableOf(scenarioResults, 'region_paths')
  const bRegions = tableOf(baselineResults, 'region_paths')
  const table = useMemo(() => {
    if (!sRegions || !current) return null
    return sideBySide(bRegions ? whereEq(bRegions, 'region_id', current) : null, whereEq(sRegions, 'region_id', current), product, [
      { name: 'price_mean', lo: 'price_mean_lo', hi: 'price_mean_hi' },
    ])
  }, [sRegions, bRegions, current, product])
  const impactTable = tableOf(impact.data, 'impact')
  const impactRow = impactTable?.rows.find((r) => cellOf(impactTable, r, 'region_id') === current)
  const col = impactTable ? columnOf(impactTable, 'fixed_basket_diff') : undefined

  if (!current) return <p className={styles.muted}>Bu hisobda hudud yo‘q.</p>
  return (
    <>
      <Select
        label="Virtual hudud"
        options={regions.map((r) => ({ id: r, label: r }))}
        selectedKey={current}
        onSelectionChange={(k) => setRegion(String(k))}
      />
      <p className={styles.note}>Virtual hudud: haqiqiy tuman emas. Agentlar soni va talab ulushi ssenariy farazlari.</p>
      {table && table.rows.length > 0 && (
        <SimChart
          table={table}
          height={220}
          descriptor={pairDescriptor(table, 'price_mean', {
            title: `${current}: o‘rtacha narx`,
            yLabel: 'Narx',
            lo: 'price_mean_lo',
            hi: 'price_mean_hi',
          })}
        />
      )}
      {impact.isError && <ErrorState description={problemMessage(impact.error)} headingLevel={3} />}
      {impactTable && impactRow && (
        <DescriptionList
          layout="stacked"
          items={[
            {
              id: 'basket',
              term: 'Qat’iy savat farqi',
              description: formatCell(numOf(impactTable, impactRow, 'fixed_basket_diff'), col),
              note: `Replikatsiya oralig‘i: ${formatInterval(numOf(impactTable, impactRow, 'fixed_basket_diff_lo'), numOf(impactTable, impactRow, 'fixed_basket_diff_hi'), col)}`,
            },
            {
              id: 'unit',
              term: 'Bir birlikka farq',
              description: formatCell(numOf(impactTable, impactRow, 'per_unit_diff'), columnOf(impactTable, 'per_unit_diff')),
            },
            {
              id: 'q',
              term: 'Miqdor o‘zgarishi',
              description: formatCell(numOf(impactTable, impactRow, 'q_change_pct'), columnOf(impactTable, 'q_change_pct'), 2),
            },
            {
              id: 'reps',
              term: 'Replikatsiyalar',
              description: formatNumber(numOf(impactTable, impactRow, 'replicates')),
            },
          ]}
        />
      )}
    </>
  )
}

function AgentView({ scenarioRun, baselineRun, product }: InspectorProps) {
  const agents = useAgents(scenarioRun.id)
  const [entity, setEntity] = useState<string | null>(null)
  const obsReplicates = Number(scenarioRun.metrics?.observation_replicates ?? 1) || 1
  const [replicate, setReplicate] = useState(0)
  const list = agents.data?.items ?? []
  const agent = list.find((a) => a.entity_id === entity) ?? list[0] ?? null
  const q = { entity_id: agent?.entity_id, replicate, limit: 1000 }
  const sObs = useObservations(scenarioRun.id, q, agent !== null)
  const bObs = useObservations(baselineRun?.id ?? null, q, agent !== null)
  // Drawn only when both runs' pages for this agent are in, so one run's series never waits beside another agent's.
  const bothIn = sObs.data !== undefined && (baselineRun === null || bObs.data !== undefined)
  const table = useMemo(
    () => (bothIn && sObs.data ? agentPathTable(bObs.data?.items ?? [], sObs.data.items) : null),
    [bothIn, sObs.data, bObs.data],
  )
  const truncated = sObs.data !== undefined && sObs.data.total > sObs.data.items.length

  if (agents.isError) return <ErrorState description={problemMessage(agents.error)} onRetry={() => void agents.refetch()} headingLevel={3} />
  if (!agents.data) return <Skeleton shape="block" height="14rem" />
  if (!agent) return <p className={styles.muted}>Bu hisobda agent yo‘q.</p>

  return (
    <>
      <div className={styles.inline}>
        <Select
          label="Virtual agent"
          options={list.map((a) => ({ id: a.entity_id, label: `${a.entity_id} · ${a.region_id}` }))}
          selectedKey={agent.entity_id}
          onSelectionChange={(k) => setEntity(String(k))}
        />
        {obsReplicates > 1 && (
          <Select
            label="Kuzatuv replikatsiyasi"
            options={Array.from({ length: obsReplicates }, (_, i) => ({ id: String(i), label: `r${i}` }))}
            selectedKey={String(replicate)}
            onSelectionChange={(k) => setReplicate(Number(k))}
          />
        )}
      </div>
      <AgentIdentity agent={agent} product={product} />
      {table && table.rows.length > 0 ? (
        <SimChart
          table={table}
          height={220}
          descriptor={pairDescriptor(table, 'price_value', { title: `${agent.entity_id}: kuzatilgan simulyatsiya narxi (r${replicate})`, yLabel: 'Narx' })}
          caption={
            truncated
              ? `Kuzatuv modeli qo‘llangan: yozilmagan kunlar bo‘sh qoladi. Ssenariydagi ${formatNumber(sObs.data?.total ?? 0)} ta yozuvdan birinchi ${formatNumber(sObs.data?.items.length ?? 0)} tasi ko‘rsatilmoqda.`
              : `Kuzatuv modeli qo‘llangan: yozilmagan kunlar bo‘sh qoladi. Ssenariyda ${formatNumber(sObs.data?.total ?? 0)} ta yozuv.`
          }
        />
      ) : sObs.isFetching || bObs.isFetching ? (
        <Skeleton shape="block" height="12rem" />
      ) : (
        <p className={styles.muted}>Bu agent uchun saqlangan kuzatuv yo‘q.</p>
      )}
      {agents.data.notes_uz.map((n) => (
        <p key={n} className={styles.note}>
          {n}
        </p>
      ))}
      <AgentSources sources={agents.data.sources} />
    </>
  )
}

function AgentIdentity({ agent, product }: { agent: SimAgent; product: string | null }) {
  const perProduct = (m: Record<string, number> | null) => (m && product && m[product] !== undefined ? formatNumber(m[product], 3) : '–')
  const items = [
    { id: 'region', term: 'Virtual hudud', description: agent.region_id },
    { id: 'owner', term: 'Egasi', description: agent.owner_disclosed ? `${agent.owner_id ?? '–'} · ${agent.branch_id ?? '–'}` : 'Detektorlarga oshkor qilinmagan' },
    {
      id: 'active',
      term: 'Faol davr',
      description: agent.active_from ? `${formatDate(agent.active_from)} – ${agent.active_until ? formatDate(agent.active_until) : '…'}` : 'Bu hisobda faol emas',
      note: agent.entrant ? 'Yangi raqobatchi (ssenariy)' : undefined,
    },
  ]
  return (
    <>
      <DescriptionList layout="stacked" items={items} />
      {agent.behaviour_withheld ? (
        <Notice tone="info" live="off" title="Narx xulqi ko‘rsatilmaydi">
          Egasi oshkor qilinmagan agentning strategiyasi, ustamasi, λ va kechikishi yashirin: markaziy tarmoq filiallari bir xil
          qiymatlarga ega, ularni ko‘rsatish detektorlar sinovidagi yashirin egalikni ochib qo‘yadi.
        </Notice>
      ) : (
        <DescriptionList
          layout="stacked"
          items={[
            { id: 'strategy', term: 'Strategiya', description: agent.strategy ? (STRATEGY_UZ[agent.strategy] ?? agent.strategy) : '–' },
            { id: 'lambda', term: 'Moslashish tezligi λ', description: agent.adjustment_speed === null ? '–' : formatNumber(agent.adjustment_speed, 3) },
            { id: 'lag', term: 'Javob kechikishi', description: agent.response_lag_days === null ? '–' : `${formatNumber(agent.response_lag_days)} kun` },
            { id: 'markup', term: 'Ustama', description: perProduct(agent.markup) },
            { id: 'proc', term: 'Xarid tannarxi koeffitsienti', description: perProduct(agent.procurement_multiplier) },
            { id: 'demand', term: 'Talab ulushi koeffitsienti', description: perProduct(agent.demand_weight) },
          ]}
        />
      )}
    </>
  )
}

function AgentSources({ sources }: { sources: AgentFieldSource[] }) {
  if (!sources.length) return null
  const columns: TableColumn<AgentFieldSource>[] = [
    { id: 'field', header: 'Xususiyat', isRowHeader: true, cell: (s) => s.label_uz },
    { id: 'base', header: 'Asos', numeric: true, cell: (s) => (s.base === null ? '–' : formatNumber(s.base, 3)) },
    {
      id: 'spread',
      header: 'Tarqoqlik',
      cell: (s) => (s.dispersion_parameter ? `${s.dispersion_parameter} = ${s.dispersion_value === null ? '–' : formatNumber(s.dispersion_value, 3)}` : '–'),
    },
    { id: 'status', header: 'Aniqlanuvchanlik', cell: (s) => (s.identifiability ? (IDENTIFIABILITY_UZ[s.identifiability] ?? s.identifiability) : '–') },
    { id: 'source', header: 'Manba', cell: (s) => <span className={styles.sourceText}>{[s.base_source, s.source].filter(Boolean).join('; ')}</span> },
  ]
  return <Table caption="Agent xususiyatlari qayerdan olingan" columns={columns} rows={sources} getRowId={(s) => s.field} layout="stacked" />
}

function Assumptions({ assumptions }: { assumptions: InspectorProps['assumptions'] }) {
  if (!assumptions.length) return null
  return (
    <details className={styles.details}>
      <summary>Ssenariy farazlari ({formatNumber(assumptions.length)})</summary>
      <ul className={styles.assumptions}>
        {assumptions.map((a) => (
          <li key={String(a.name)}>
            <span className={styles.mono}>{a.name}</span>
            <span>
              {a.value === null || a.value === undefined ? '–' : typeof a.value === 'number' ? formatNumber(a.value, Math.abs(a.value) < 10 ? 3 : 0) : String(a.value)}
              {a.unit ? ` ${String(a.unit)}` : ''}
            </span>
            {typeof a.identifiability === 'string' && <span className={styles.muted}>{IDENTIFIABILITY_UZ[a.identifiability] ?? a.identifiability}</span>}
          </li>
        ))}
      </ul>
    </details>
  )
}
