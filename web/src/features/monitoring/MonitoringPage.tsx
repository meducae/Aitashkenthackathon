/**
 * Monitoring markazi (/monitoring), the workspace home and command center (README decision 35). A strip of key
 * figures (high-priority leads, ongoing increase episodes, open cases, overdue sources); the chosen product's price in
 * every region and its series on each market side; the surveillance panels (ongoing episodes, leads with their cases,
 * recent price events); the economic context; and how fresh each dataset is. Every figure comes from a service over
 * the current snapshot. Without observed daily exchange data the surveillance panels run on the organizer's synthetic
 * sample through the same services, each marked "Namuna maʼlumot" (README decision 53); no panel mixes the two.
 */
import { lazy, Suspense, useEffect, type ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import type { DataFreshnessOut } from '../../api/generated/openapi'
import { useAuth } from '../../app/auth'
import { ResultChart } from '../../charts/ResultChart'
import {
  Badge,
  DemoBadge,
  EmptyState,
  ErrorState,
  Link,
  Notice,
  PageHeader,
  Select,
  Skeleton,
  Table,
  type TableColumn,
} from '../../design-system/components'
import { Kpi, KpiStrip, PageGrid, Panel, Region } from '../../design-system/layout'
import { formatDate, formatDateTime, formatDecimalString, formatNumber, formatPercent } from '../../lib/format'
import { CBU_BASE_RATE, useReferenceRates, useRequirements } from '../goods/api'
import { rateOn, todayIso } from '../goods/model'
import { AsOf, StaleNotice } from '../shared/AsOf'
import { DataClassBadge, SourceLink } from '../shared/DataClassBadge'
import { ResultLimitations } from '../shared/ResultLimitations'
import { seriesChart } from '../shared/seriesChart'
import { freshnessOf, type FreshnessOut, useFreshness } from '../shared/sourcesApi'
import { isNoSnapshot, useDatasets, useEpisodes, useOpenCasesForSignals, useSignals } from '../uzex/api'
import { PRIORITY } from '../uzex/present'
import type { Episode, EpisodeQuery, SignalQuery, SurveillanceDataset, SurveillanceSignal } from '../uzex/types'
import { LazyMarketHeatmap, LazyMarketWatchPanel } from '../intl'
import { LazyMonitoringMap3D } from '../local/spatial/LazyMonitoringMap3D'
import { pickProductKey, regionalSource } from './regions'
import { useDataFreshness, useFactor, useObservationCatalogue, useOpenCaseCount } from './api'
import { MarketPanels } from './MarketPanels'
import { Observation } from './Observation'
import { ExchangeMovers } from './ExchangeMovers'
import { Queue } from './Queue'
import { ScopeLine } from './ScopeLine'
import { SelectionRow } from './SelectionRow'
import {
  FRESHNESS_STATUS,
  daysBefore,
  episodeHref,
  freshnessStatus,
  lastObservation,
  monitoringSelection,
  productLabelOf,
  signalLine,
  SCOPE_LABEL,
  sampleCases,
  seriesLabel,
  signalHref,
  surveillancePool,
  type MonitoringParams,
  type SurveillanceScope,
} from './model'
import styles from './MonitoringPage.module.css'
import { useTerminalState } from '../../workspace/terminal'
import { TopbarPortal } from '../../workspace/TopbarPortal'

// The market ticker (directive 11 §8), loaded on its own so the page's chunk does not carry it; read only here.
const MarketTicker = lazy(() => import('../ticker/MarketTicker').then((m) => ({ default: m.MarketTickerStandalone })))
const TopMovers = lazy(() => import('../ticker/TopMovers').then((m) => ({ default: m.MonitoringTopMovers })))
// The map's week strip (atlas): its own chunk, like the map, so the page chunk stays small.
const WeekStrip = lazy(() => import('../local/spatial/WeekStrip'))

// A few rows each (the full lists are one link away on /uzex), so the key figures stay above the fold.
const EPISODES = 5
const LEADS = 5
const FACTOR_DAYS = 180

/**
 * One query per panel; the strip reads the same pages the panels show (shared cache), plus a one-row page of the high
 * tier for its count. Signals come in the service's priority order (priority_rank), so the leads are its first page.
 */
const episodesQuery = (d: SurveillanceDataset): EpisodeQuery => ({ dataset_id: d.dataset_id, status: 'ongoing', limit: EPISODES, offset: 0 })
const leadsQuery = (d: SurveillanceDataset): SignalQuery => ({ dataset_id: d.dataset_id, limit: LEADS, offset: 0 })
const highTierQuery = (d: SurveillanceDataset): SignalQuery => ({ dataset_id: d.dataset_id, tier: 'high', limit: 1, offset: 0 })

/** The surveillance dataset as panels name it: the organizer's sample is always called synthetic exchange deals. */
interface Surveillance {
  dataset: SurveillanceDataset
  /** The organizer's synthetic sample standing in for missing observed data (README decision 53). */
  demo: boolean
}

export default function MonitoringPage() {
  // One state for the page and its map (decision 62); legacy keys (`dataset`, `eval`, `product`) are read as theirs.
  const [terminal, updateTerminal] = useTerminalState()
  const filters = monitoringSelection(terminal)
  // The chosen product's name for the queue's note (the catalogue the selection row reads; cached, no second request).
  const catalogueQ = useObservationCatalogue()
  const regional = regionalSource(catalogueQ.data ?? [])
  const productLabel = regional ? pickProductKey(regional.dataset, filters.product)?.label : undefined
  // The scope the queue counts (and the KPIs and ranking): page-local, «Barcha birja shartnomalari» by default.
  const [search] = useSearchParams()
  const scope: SurveillanceScope = search.get('scope') === 'social_basket' ? 'social_basket' : 'all'
  const update = (change: Partial<MonitoringParams>) =>
    updateTerminal(
      {
        ...(change.dataset !== undefined && { dataset_id: change.dataset }),
        ...(change.product !== undefined && { product_key: change.product }),
      },
      { history: 'replace' },
    )
  const { can } = useAuth()
  const datasetsQ = useDatasets()
  const { pool, demo } = surveillancePool(datasetsQ.data ?? [], filters.synthetic)
  const dataset = pool.find((d) => d.dataset_id === filters.dataset) ?? pool[0]
  const surveillance: Surveillance | null = dataset ? { dataset, demo } : null
  // The source's freshness (GET /sources/freshness): a stale source never supplies a current headline.
  const freshnessQ = useFreshness()
  const freshness = freshnessOf(freshnessQ.data, dataset?.dataset_id)
  const canSources = can('sources.read')
  const dataFreshnessQ = useDataFreshness(canSources)

  useEffect(() => {
    document.title = 'Monitoring markazi'
  }, [])

  // The surveillance side: its queue sits beside the map, its episodes under «Batafsil». One state for both.
  let surveillanceState: ReactNode = null
  if (datasetsQ.isPending) {
    surveillanceState = (
      <div role="status" aria-label="Kuzatuv maʼlumotlari yuklanmoqda">
        <Skeleton shape="block" height="22rem" />
      </div>
    )
  } else if (datasetsQ.isError && isNoSnapshot(datasetsQ.error)) {
    surveillanceState = (
      <EmptyState
          icon="layer"
          title="Tahliliy snapshot hali qurilmagan"
          description={`${problemMessage(datasetsQ.error)} Hodisalar va epizodlar snapshot qurilib, kuzatuv hisoblangach shu yerda ko‘rinadi.`}
          action={<Link href="/uzex?tab=csv">CSV faylni tekshirish</Link>}
      />
    )
  } else if (datasetsQ.isError) {
    surveillanceState = (
      <ErrorState
        title="Kuzatuv to‘plamlari yuklanmadi"
        description={problemMessage(datasetsQ.error)}
        onRetry={() => datasetsQ.refetch()}
        isRetrying={datasetsQ.isFetching}
      />
    )
  } else if (!surveillance) {
    surveillanceState = (
      <EmptyState
        icon="layer"
        title="Kuzatuv to‘plami ulanmagan"
        description="Joriy snapshotda birja kuzatuvi uchun to‘plam yo‘q. Birja va chakana narxlar xarita ostidagi panellarda."
      />
    )
  }

  const built = dataFreshnessQ.data?.built_at
  return (
    <div className={styles.page} data-density="compact">
      {/* The market ticker sits in the shell's top bar, as high as it goes (the user's order); on phones, where the bar
          has no room and hides its slot, it runs right under the bar instead. */}
      <TopbarPortal>
        <Suspense fallback={null}>
          <MarketTicker placement="topbar" />
        </Suspense>
      </TopbarPortal>
      <div className={styles.ticker}>
        <Suspense fallback={null}>
          <MarketTicker />
        </Suspense>
      </div>
      <PageHeader
        title="Monitoring markazi"
        meta={built ? <span className={styles.snapshotChip}>Joriy snapshot: {formatDateTime(built)}</span> : undefined}
        actions={
          pool.length > 1 ? (
            <Select
              label="Kuzatuv to‘plami"
              options={pool.map((d) => ({ id: d.dataset_id, label: d.label }))}
              selectedKey={dataset?.dataset_id ?? null}
              onSelectionChange={(key) => key !== null && update({ dataset: String(key) })}
              className={styles.datasetSelect}
            />
          ) : undefined
        }
      />
      {dataset && <StaleNotice freshness={freshness} label={dataset.label} />}
      {/* The first screen (directive 15 §13): the selection, then the 3D map as the dominant canvas with the queue
          beside it. Everything else follows under «Batafsil». */}
      {/* Two columns on wide screens (F2h): the controls with the map straight under them, and the headline KPI card
          over the queue, so the card never pushes the map down. On phones one column in the order selection, main
          observation, map, queue. */}
      <div className={styles.hero}>
        <div className={styles.heroMain}>
          <SelectionRow />
          <section className={styles.heroMap} aria-label="Hududlar xaritasi">
            <Suspense fallback={<Skeleton shape="block" height="28rem" />}>
              <LazyMonitoringMap3D compactHeader />
            </Suspense>
            <Suspense fallback={null}>
              <WeekStrip />
            </Suspense>
          </section>
        </div>
        <div className={styles.heroSide}>
          <Observation />
          <div className={styles.heroQueue}>
          {surveillance ? (
            <Queue
              dataset={surveillance.dataset}
              demo={surveillance.demo}
              scope={scope}
              scopeLabel={SCOPE_LABEL[scope]}
              productLabel={productLabel}
            />
          ) : (
            surveillanceState
          )}
          </div>
        </div>
      </div>
      {/* One compact scope line instead of the key-figure cards (directive 12 §5.1); the cards follow under «Batafsil». */}
      {surveillance && <ScopeLine dataset={surveillance.dataset} scope={scope} />}
      <section className={styles.details} aria-labelledby="monitoring-details">
        <h2 id="monitoring-details" className={styles.detailsTitle}>
          Batafsil
        </h2>
        <StatusStrip
          surveillance={surveillance}
          surveillancePending={datasetsQ.isPending}
          dataFreshness={canSources ? dataFreshnessQ : null}
        />
        <Suspense fallback={null}>
          <TopMovers />
        </Suspense>
        {/* Exchange contracts ranked on their own one window (surveillance), beside the read model's movers above. */}
        {surveillance && <ExchangeMovers dataset={surveillance.dataset} demo={surveillance.demo} scope={scope} />}
        {surveillance && <FocusCards surveillance={surveillance} />}
        <PageGrid>
          <Region span={12}>
            <LazyMarketHeatmap />
          </Region>
          <MarketPanels productKey={filters.product} onProductChange={(product) => update({ product })} productSelect={false} />
          <Region span={12}>
            <LazyMarketWatchPanel />
          </Region>
          {surveillance && (
            <>
              <Region span={7}>
                <EpisodesPanel surveillance={surveillance} freshness={freshness} />
              </Region>
              <Region span={5}>
                <LeadsPanel surveillance={surveillance} />
              </Region>
            </>
          )}
          {canSources && (
            <Region span={8}>
              <FreshnessPanel query={dataFreshnessQ} />
            </Region>
          )}
          <Region span={4}>
            <EconomyPanel />
          </Region>
        </PageGrid>
      </section>
    </div>
  )
}

interface CountQuery {
  isPending: boolean
  isError: boolean
  error: unknown
  /** The previous key's page kept while the next one loads (keepPreviousData): another dataset's figure. */
  isPlaceholderData?: boolean
  data?: { total?: number | null }
}

/** A Kpi's value and state from a page query's total; another dataset's total is never shown as this one's. */
function countCell(q: CountQuery, waiting = false) {
  if (waiting || q.isPending || q.isPlaceholderData) return { status: 'loading' as const }
  if (q.isError) return { status: 'unavailable' as const, unavailableText: problemMessage(q.error) }
  return { value: formatNumber(q.data?.total ?? 0) }
}

function StatusStrip({
  surveillance,
  surveillancePending,
  dataFreshness,
}: {
  surveillance: Surveillance | null
  surveillancePending: boolean
  dataFreshness: { isPending: boolean; isError: boolean; error: unknown; data?: DataFreshnessOut } | null
}) {
  const { can } = useAuth()
  const canSignals = can('signals.read')
  const canCases = can('cases.read') || can('cases.read_all')
  const dataset = surveillance?.dataset
  const highQ = useSignals(canSignals && dataset ? highTierQuery(dataset) : null)
  const episodesQ = useEpisodes(dataset ? episodesQuery(dataset) : null)
  const casesQ = useOpenCaseCount(canCases)
  const cases = sampleCases(casesQ.data)
  // Without a surveillance dataset (and not loading one) its two figures have no source to read.
  const noDataset = !dataset && !surveillancePending
  // Each surveillance figure names its data class and source: the organizer's sample carries the Kpi's own demo badge.
  const source = dataset ? <KpiSource surveillance={surveillance} /> : undefined

  return (
    <KpiStrip label="Monitoring holati" className={styles.strip}>
      {canSignals && (
        <Kpi
          label="Yuqori ustuvorlikdagi signallar"
          {...(noDataset ? { status: 'unavailable' as const, unavailableText: 'Kuzatuv to‘plami yo‘q' } : countCell(highQ, surveillancePending))}
          unit="ta"
          meta={
            <>
              {source}
            </>
          }
          demo={surveillance?.demo}
        />
      )}
      <Kpi
        label="Davom etayotgan o‘sish epizodlari"
        {...(noDataset ? { status: 'unavailable' as const, unavailableText: 'Kuzatuv to‘plami yo‘q' } : countCell(episodesQ, surveillancePending))}
        unit="ta"
        meta={
          <>
            {dataset?.coverage_end && <span>Holat: {formatDate(dataset.coverage_end)}</span>}
            {source}
          </>
        }
        demo={surveillance?.demo}
      />
      {canCases && (
        // Cases opened on the organizer's sample carry its label, as every figure read from it does.
        <Kpi
          label="Ochiq tekshiruvlar"
          {...countCell(casesQ)}
          unit="ta"
          demo={cases.all}
          meta={cases.count > 0 && !cases.all ? `Sizga ko‘rinadiganlari · ${cases.count} tasi namuna maʼlumot` : 'Sizga ko‘rinadiganlari'}
        />
      )}
      {dataFreshness && <OverdueKpi query={dataFreshness} />}
    </KpiStrip>
  )
}

/** A surveillance figure's source line: its dataset, and the data class unless the Kpi already shows the demo badge. */
function KpiSource({ surveillance }: { surveillance: Surveillance | null }) {
  if (!surveillance) return null
  const { dataset, demo } = surveillance
  return (
    <span className={styles.kpiSource}>
      <span>Manba: {dataset.label}</span>
      {!demo && <DataClassBadge value={dataset.data_class} size="sm" />}
    </span>
  )
}

const FOCUS = 3

/**
 * The command view's focus row: the first ongoing episodes and the first leads in the service's priority order, as
 * compact cards linking to their series. It reads the same pages as the strip and the panels (shared cache).
 */
function FocusCards({ surveillance }: { surveillance: Surveillance }) {
  const { dataset, demo } = surveillance
  const labelOf = productLabelOf(useObservationCatalogue().data, dataset.dataset_id)
  const { can } = useAuth()
  const canSignals = can('signals.read')
  const episodesQ = useEpisodes(episodesQuery(dataset))
  const leadsQ = useSignals(canSignals ? leadsQuery(dataset) : null)
  const episodesReady = !episodesQ.isPending && !episodesQ.isPlaceholderData
  const leadsReady = !canSignals || (!leadsQ.isPending && !leadsQ.isPlaceholderData)
  const episodes = episodesReady && !episodesQ.isError ? (episodesQ.data?.items ?? []).slice(0, FOCUS) : []
  const leads = canSignals && leadsReady && !leadsQ.isError ? (leadsQ.data?.items ?? []).slice(0, FOCUS) : []
  // Errors are stated by the panels below; here only what loaded is shown.
  if (episodesReady && leadsReady && episodes.length === 0 && leads.length === 0) {
    if (episodesQ.isError || leadsQ.isError) return null
    return (
      <section className={styles.focus} aria-label="Diqqat markazida">
        <p className={styles.muted}>Diqqat markazida: {dataset.label} bo‘yicha davom etayotgan epizod yoki signal yo‘q.</p>
      </section>
    )
  }
  return (
    <section className={styles.focus} aria-label="Diqqat markazida">
      <ul className={styles.focusList}>
        {!episodesReady && <li className={styles.focusCard} aria-busy="true"><Skeleton shape="block" height="4.5rem" /></li>}
        {episodes.map((e) => (
          <li key={`e-${e.id}`} className={styles.focusCard} data-kind="episode">
            <span className={styles.focusKind}>
              O‘sish epizodi
              {demo ? <DemoBadge /> : <DataClassBadge value={dataset.data_class} size="sm" />}
            </span>
            <Link href={episodeHref(e, demo)} className={styles.clamp}>
              <span title={e.entity_label}>{e.entity_label}</span>
            </Link>
            <span className={styles.mutedClamp} title={seriesLabel(dataset, e.product_key, e.price_type, labelOf(e.product_key))}>
              {seriesLabel(dataset, e.product_key, e.price_type, labelOf(e.product_key))}
            </span>
            <span className={styles.focusMeta}>
              <span className={styles.focusR} data-direction={e.cumulative_pct > 0 ? 'up' : e.cumulative_pct < 0 ? 'down' : undefined}>
                Jami R {formatPercent(e.cumulative_pct, 2)}
              </span>
              <span>Boshlangan: {formatDate(e.start_date)}</span>
            </span>
          </li>
        ))}
        {!leadsReady && <li className={styles.focusCard} aria-busy="true"><Skeleton shape="block" height="4.5rem" /></li>}
        {leads.map((s) => {
          const href = signalHref(s, dataset.dataset_id, demo)
          // Built from the signal's own fields, not its stored title (web9).
          const line = signalLine(s, labelOf(s.product_key))
          return (
            <li key={`s-${s.id}`} className={styles.focusCard} data-kind="signal">
              <span className={styles.focusKind}>
                Signal
                <PriorityBadge tier={s.priority_tier} />
                {demo && <DemoBadge />}
              </span>
              {href ? (
                <Link href={href} className={styles.clamp2}>
                  <span title={line}>{line}</span>
                </Link>
              ) : (
                <span className={styles.clamp2} title={line}>
                  {line}
                </span>
              )}
              <span className={styles.focusMeta}>
                {s.start_date === s.end_date ? formatDate(s.end_date) : `${formatDate(s.start_date)} – ${formatDate(s.end_date)}`}
              </span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function OverdueKpi({ query }: { query: { isPending: boolean; isError: boolean; error: unknown; data?: DataFreshnessOut } }) {
  if (query.isPending) return <Kpi label="Kechikkan manbalar" status="loading" />
  if (query.isError || !query.data) {
    return <Kpi label="Kechikkan manbalar" status="unavailable" unavailableText={problemMessage(query.error)} />
  }
  // The service flags each dataset whose next period is due (overdue); datasets without a schedule carry null.
  const scheduled = query.data.datasets.filter((d) => d.overdue === true || d.overdue === false)
  const overdue = scheduled.filter((d) => d.overdue === true)
  return (
    <Kpi
      label="Kechikkan manbalar"
      value={formatNumber(overdue.length)}
      unit={`/ ${formatNumber(scheduled.length)} jadvalli`}
      meta={overdue.length ? overdue.map((d) => d.label).join(', ') : 'Jadvalli to‘plamlar o‘z vaqtida'}
    />
  )
}

/** The meta line of a surveillance panel: which dataset, and for the sample that it is synthetic exchange deals. */
function datasetMeta({ dataset }: Surveillance, extra?: string): string {
  return [dataset.label, extra].filter(Boolean).join(' · ')
}

function uzexHref({ dataset, demo }: Surveillance): string {
  return `/uzex?dataset=${encodeURIComponent(dataset.dataset_id)}${demo ? '&eval=1' : ''}`
}

function EpisodesPanel({ surveillance, freshness }: { surveillance: Surveillance; freshness: FreshnessOut | undefined }) {
  const { dataset, demo } = surveillance
  const labelOf = productLabelOf(useObservationCatalogue().data, dataset.dataset_id)
  const stale = freshness?.status === 'stale'
  const episodesQ = useEpisodes(episodesQuery(dataset))
  const columns: TableColumn<Episode>[] = [
    {
      id: 'entity',
      header: 'Korxona · tovar',
      isRowHeader: true,
      cell: (e) => (
        <span className={styles.stack}>
          <Link href={episodeHref(e, demo)} className={styles.clamp}>
            <span title={e.entity_label}>{e.entity_label}</span>
          </Link>
          <span className={styles.mutedClamp} title={seriesLabel(dataset, e.product_key, e.price_type, labelOf(e.product_key))}>
            {seriesLabel(dataset, e.product_key, e.price_type, labelOf(e.product_key))}
          </span>
        </span>
      ),
    },
    { id: 'start', header: 'Boshlangan', cell: (e) => formatDate(e.start_date) },
    { id: 'increases', header: 'O‘sishlar', numeric: true, cell: (e) => e.increases },
    {
      id: 'r',
      header: 'Jami R',
      numeric: true,
      // Each R links to its evidence (the rows, their source file and line, the formula) and states its as-of date: the
      // episode's last observation, which for an ongoing episode is the series' latest one.
      cell: (e) => (
        <span className={styles.figureStack}>
          <Link href={`${episodeHref(e, demo)}#dalil`} aria-label={`Jami R ${formatPercent(e.cumulative_pct, 2)}: manba dalillari`}>
            {formatPercent(e.cumulative_pct, 2)}
          </Link>
          <AsOf date={e.end_date} freshness={freshness} />
        </span>
      ),
    },
  ]
  const current = !episodesQ.isPlaceholderData
  const shown = current ? (episodesQ.data?.items.length ?? 0) : 0
  const total = current ? (episodesQ.data?.total ?? 0) : 0
  return (
    <Panel
      level="secondary"
      // A stale source's open episodes are its last state, not a current headline.
      title={stale ? 'Maʼlumot oxirida ochiq qolgan o‘sish epizodlari' : 'Davom etayotgan o‘sish epizodlari'}
      // Ongoing = not closed by the end of the data: the panel states that date, so it does not read as today.
      meta={datasetMeta(surveillance, dataset.coverage_end ? `Holat: ${formatDate(dataset.coverage_end)} (maʼlumot oxiri)` : undefined)}
      demo={demo}
      actions={<Link href={uzexHref(surveillance)}>UZEX kuzatuvi</Link>}
      footer={
        <>
          R = 100 × (oxirgi narx / epizoddan oldingi narx − 1), kunlik foizlar yig‘indisi emas.
          {total > shown ? ` ${shown} / ${formatNumber(total)} ko‘rsatilgan.` : ''}
        </>
      }
    >
      {/* While another dataset's page stands in (keepPreviousData), its rows would read as this dataset's. */}
      {episodesQ.isPending || episodesQ.isPlaceholderData ? (
        <Skeleton shape="block" height="14rem" />
      ) : episodesQ.isError ? (
        <ErrorState
          headingLevel={3}
          title="Epizodlar yuklanmadi"
          description={problemMessage(episodesQ.error)}
          onRetry={() => episodesQ.refetch()}
          isRetrying={episodesQ.isFetching}
        />
      ) : (
        <Table
          caption="Davom etayotgan o‘sish epizodlari"
          hideCaption
          columns={columns}
          rows={episodesQ.data.items}
          getRowId={(e) => e.id}
          emptyMessage="Maʼlumot oxirida davom etayotgan o‘sish epizodi yo‘q."
        />
      )}
    </Panel>
  )
}

function LeadsPanel({ surveillance }: { surveillance: Surveillance }) {
  const { dataset, demo } = surveillance
  const labelOf = productLabelOf(useObservationCatalogue().data, dataset.dataset_id)
  const { can } = useAuth()
  const allowed = can('signals.read')
  const leadsQ = useSignals(allowed ? leadsQuery(dataset) : null)
  // Another dataset's page kept while this one loads is not this dataset's leads.
  const current = !leadsQ.isPlaceholderData
  const leads = current ? (leadsQ.data?.items ?? []) : []
  const total = current ? (leadsQ.data?.total ?? 0) : 0
  // The open case of each lead, in one request for the whole list.
  const cases = useOpenCasesForSignals(leads.map((s) => s.signal_key))
  return (
    <Panel
      level="secondary"
      title="Tekshiruv ustuvorliklari"
      meta={datasetMeta(surveillance, 'ustuvorlik tartibida')}
      demo={demo}
      actions={total > leads.length ? <Link href={uzexHref(surveillance)}>Barchasi ({formatNumber(total)})</Link> : undefined}
      footer="Signal tahlilchi uchun yo‘nalish, huquqbuzarlik xulosasi emas. Ustuvorlik — tartib, ehtimollik emas."
    >
      {!allowed ? (
        <Notice tone="info" title="Signallarni ko‘rish uchun ruxsat kerak">
          Bu bo‘lim <code>signals.read</code> ruxsati bor foydalanuvchilarga ko‘rinadi.
        </Notice>
      ) : leadsQ.isPending || !current ? (
        <Skeleton shape="block" height="14rem" />
      ) : leadsQ.isError ? (
        <ErrorState
          headingLevel={3}
          title="Ustuvorliklar yuklanmadi"
          description={problemMessage(leadsQ.error)}
          onRetry={() => leadsQ.refetch()}
          isRetrying={leadsQ.isFetching}
        />
      ) : leads.length === 0 ? (
        <p className={styles.muted}>Bu to‘plamda kuzatuv qoidalari signal aniqlamagan.</p>
      ) : (
        <ol className={styles.leads} aria-label="Ustuvor signallar">
          {leads.map((s) => {
            const href = signalHref(s, dataset.dataset_id, demo)
            const open = cases.byKey.get(s.signal_key)
            const line = signalLine(s, labelOf(s.product_key))
            return (
              <li key={s.id} className={styles.lead}>
                {href ? (
                  <Link href={href} className={styles.clamp2}>
                    <span title={line}>{line}</span>
                  </Link>
                ) : (
                  <span className={styles.clamp2} title={line}>
                    {line}
                  </span>
                )}
                <span className={styles.leadMeta}>
                  <PriorityBadge tier={s.priority_tier} />
                  <span>
                    {s.start_date === s.end_date ? formatDate(s.end_date) : `${formatDate(s.start_date)} – ${formatDate(s.end_date)}`}
                  </span>
                  {open && (
                    <Link href={`/tekshiruvlar/${encodeURIComponent(open.id)}`} className={styles.caseLink}>
                      Ochiq tekshiruv
                    </Link>
                  )}
                </span>
              </li>
            )
          })}
        </ol>
      )}
    </Panel>
  )
}

function EconomyPanel() {
  const today = todayIso()
  const usdQ = useFactor({ factor_id: 'usd_uzs', date_from: daysBefore(today, FACTOR_DAYS), freq: 'day' })
  const ratesQ = useReferenceRates(CBU_BASE_RATE)
  const usd = usdQ.data ?? undefined // null: the snapshot has no observed rate (labelled empty state)
  const chart = usd ? seriesChart(usd, 'usd_uzs', 'Kurs') : null
  const last = lastObservation(usd)
  const rate = ratesQ.data ? rateOn(ratesQ.data, today) : undefined
  // The requirement that uses the base rate as its threshold: its window and clause come from the stored legal text.
  const requirementsQ = useRequirements()
  const requirement = requirementsQ.data?.find((r) => r.parameters.threshold_rate_id === CBU_BASE_RATE)
  return (
    <Panel level="secondary" title="Iqtisodiy ko‘rsatkichlar" meta="Markaziy bankning rasmiy kursi va asosiy stavkasi">
      <div className={styles.factor}>
        <div className={styles.factorHead}>
          <h3 className={styles.subTitle}>USD/UZS</h3>
          {usd && <DataClassBadge value={usd.context.provenance} size="sm" />}
        </div>
        {usdQ.isPending ? (
          <Skeleton shape="block" height="12rem" />
        ) : usdQ.isError ? (
          <ErrorState
            headingLevel={3}
            title="Kurs yuklanmadi"
            description={problemMessage(usdQ.error)}
            onRetry={() => usdQ.refetch()}
            isRetrying={usdQ.isFetching}
          />
        ) : !chart || !last ? (
          <p className={styles.muted}>So‘nggi {FACTOR_DAYS} kunda kurs kuzatuvi yo‘q.</p>
        ) : (
          <>
            <p className={styles.factorValue}>
              {typeof last.value === 'string' ? formatDecimalString(last.value, 2) : String(last.value)}
              {last.unit ? ` ${last.unit}` : ''}
              <span className={styles.muted}> · {formatDate(last.date)}</span>
            </p>
            <ResultChart descriptor={chart.descriptor} table={chart.table} height={200} />
            <p className={styles.muted}>Manba: {usd!.context.dataset_label}</p>
            <ResultLimitations result={usd} />
          </>
        )}
      </div>
      <div className={styles.factor}>
        <h3 className={styles.subTitle}>Asosiy stavka</h3>
        {ratesQ.isPending ? (
          <Skeleton shape="text" lines={2} />
        ) : ratesQ.isError ? (
          <p className={styles.muted}>{problemMessage(ratesQ.error)}</p>
        ) : rate ? (
          <>
            <p className={styles.factorValue}>{formatDecimalString(rate.value, 2)}% yillik</p>
            <p className={styles.muted}>
              {formatDate(rate.effective_from)} dan · <SourceLink url={rate.source_url} />
            </p>
            {requirement && (
              <p className={styles.muted}>
                {typeof requirement.parameters.window_days === 'number'
                  ? `Ijtimoiy ahamiyatga ega mahsulotlar uchun ${requirement.parameters.window_days} kunlik keskin o‘sish chegarasi`
                  : 'Ijtimoiy ahamiyatga ega mahsulotlar uchun keskin o‘sish chegarasi'}{' '}
                ({requirement.clause}).{' '}
                <Link href="/tovarlar?registry=essential_goods">Talab</Link>
              </p>
            )}
          </>
        ) : (
          <p className={styles.muted}>Bugungi sana uchun saqlangan stavka yo‘q.</p>
        )}
      </div>
    </Panel>
  )
}

type FreshnessRow = DataFreshnessOut['datasets'][number]

function FreshnessPanel({ query }: { query: { isPending: boolean; isError: boolean; error: unknown; data?: DataFreshnessOut; refetch: () => unknown; isFetching: boolean } }) {
  const columns: TableColumn<FreshnessRow>[] = [
    {
      id: 'dataset',
      header: 'Maʼlumotlar to‘plami va sinfi',
      isRowHeader: true,
      // The class sits under the name: one column fewer, so names do not break into a column of words.
      cell: (d) => (
        <span className={styles.stack}>
          {d.label}
          <DataClassBadge value={d.data_class} size="sm" />
        </span>
      ),
    },
    {
      id: 'newest',
      header: 'Eng yangi kuzatuv',
      cell: (d) => <span className={styles.nowrap}>{d.newest_obs_date ? formatDate(d.newest_obs_date) : '—'}</span>,
    },
    {
      id: 'status',
      header: 'Holat',
      cell: (d) => {
        const s = FRESHNESS_STATUS[freshnessStatus(d.overdue)]
        return (
          <Badge size="sm" tone={s.tone} icon={s.icon}>
            {s.label}
          </Badge>
        )
      },
    },
    {
      id: 'next',
      header: 'Keyingi davr',
      cell: (d) => <span className={styles.nowrap}>{d.next_period_available_from ? `${formatDate(d.next_period_available_from)} dan` : '—'}</span>,
    },
  ]
  return (
    <Panel
      level="secondary"
      title="Maʼlumot yangiligi va sinflari"
      meta={query.data ? `Joriy snapshot ${formatDateTime(query.data.built_at)} · har bir to‘plam o‘z sinfi bilan` : undefined}
      actions={<Link href="/manbalar">Manbalar va metodologiya</Link>}
    >
      {query.isPending ? (
        <Skeleton shape="block" height="12rem" />
      ) : query.isError || !query.data ? (
        <ErrorState
          headingLevel={3}
          title="Maʼlumot yangiligi yuklanmadi"
          description={problemMessage(query.error)}
          onRetry={() => query.refetch()}
          isRetrying={query.isFetching}
        />
      ) : (
        <Table
          caption="Maʼlumot yangiligi"
          hideCaption
          columns={columns}
          rows={query.data.datasets}
          getRowId={(d) => d.dataset_id}
          emptyMessage="Joriy snapshotda to‘plam yo‘q."
        />
      )}
    </Panel>
  )
}

function PriorityBadge({ tier }: { tier: SurveillanceSignal['priority_tier'] }) {
  const p = PRIORITY[tier]
  return (
    <Badge size="sm" tone={p.tone}>
      {p.label}
    </Badge>
  )
}
