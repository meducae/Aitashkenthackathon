/**
 * Monitoring markazi (/monitoring): the analyst's start screen. Recent price events (surveillance signals), ongoing
 * increase episodes, the highest-priority leads, the economic context (CBU USD/UZS, base rate) and how fresh each
 * dataset is, with its data class. Every figure comes from an API; there are no summary KPI tiles.
 */
import { useEffect } from 'react'
import { useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import { ResultChart } from '../../charts/ResultChart'
import {
  Badge,
  EmptyState,
  ErrorState,
  Link,
  Notice,
  PageHeader,
  Section,
  Select,
  Skeleton,
  Table,
  type TableColumn,
} from '../../design-system/components'
import { formatDate, formatDecimalString, formatPercent } from '../../lib/format'
import { CBU_BASE_RATE, useReferenceRates, useRequirements } from '../goods/api'
import { rateOn, todayIso } from '../goods/model'
import { DataClassBadge, SourceLink } from '../shared/DataClassBadge'
import { ResultLimitations } from '../shared/ResultLimitations'
import { SYNTHETIC_REGISTRY_LABEL } from '../shared/dataClass'
import { seriesChart } from '../shared/seriesChart'
import { isNoSnapshot, useDatasets, useEpisodes, useRunsByDataset, useSignals } from '../uzex/api'
import { eligibleDatasets } from '../uzex/filters'
import { PRIORITY } from '../uzex/present'
import type { Episode, SurveillanceDataset, SurveillanceSignal } from '../uzex/types'
import { useFactor } from './api'
import {
  RUN_STATUS,
  daysBefore,
  seriesLabel,
  episodeHref,
  lastObservation,
  latestRun,
  parseMonitoringParams,
  signalHref,
  toMonitoringParams,
  type MonitoringParams,
} from './model'
import { AsOf, StaleNotice } from '../shared/AsOf'
import { freshnessOf, type FreshnessOut, useFreshness } from '../shared/sourcesApi'
import styles from './MonitoringPage.module.css'

const EVENTS = 15
const EPISODES = 15
const LEADS = 8
const FACTOR_DAYS = 180

export default function MonitoringPage() {
  const [params, setParams] = useSearchParams()
  const filters = parseMonitoringParams(params)
  const update = (change: Partial<MonitoringParams>) =>
    setParams(toMonitoringParams({ ...filters, ...change }), { replace: true })
  const datasetsQ = useDatasets()
  const eligible = eligibleDatasets(datasetsQ.data ?? [], filters.synthetic)
  const dataset = eligible.find((d) => d.dataset_id === filters.dataset) ?? eligible[0]
  // The source's freshness (GET /sources/freshness): a stale source never supplies a current headline.
  const freshnessQ = useFreshness()
  const freshness = freshnessOf(freshnessQ.data, dataset?.dataset_id)

  useEffect(() => {
    document.title = 'Monitoring markazi'
  }, [])

  let main: React.ReactNode
  if (datasetsQ.isPending) {
    main = (
      <div className={styles.columns} role="status" aria-label="Monitoring maʼlumotlari yuklanmoqda">
        <Skeleton shape="block" height="22rem" />
        <Skeleton shape="block" height="22rem" />
      </div>
    )
  } else if (datasetsQ.isError && isNoSnapshot(datasetsQ.error)) {
    main = (
      <EmptyState
        icon="layer"
        title="Tahliliy snapshot hali qurilmagan"
        description={`${problemMessage(datasetsQ.error)} Hodisalar va epizodlar snapshot qurilib, kuzatuv hisoblangach shu yerda ko‘rinadi.`}
        action={<Link href="/uzex?tab=csv">CSV faylni tekshirish</Link>}
      />
    )
  } else if (datasetsQ.isError) {
    main = (
      <ErrorState
        title="Maʼlumotlar to‘plamlari yuklanmadi"
        description={problemMessage(datasetsQ.error)}
        onRetry={() => datasetsQ.refetch()}
        isRetrying={datasetsQ.isFetching}
      />
    )
  } else if (!dataset) {
    main = (
      <EmptyState
        icon="layer"
        title={filters.synthetic ? 'Sintetik baholash to‘plami yo‘q' : 'Kunlik birja kuzatuvi hali yo‘q'}
        description={
          filters.synthetic
            ? 'Joriy snapshotda sintetik baholash maʼlumotlari yo‘q.'
            : 'Joriy snapshotda korxonalar bo‘yicha kunlik birja narx qatori yo‘q, shuning uchun epizod va signallar hisoblanmadi. Haftalik birja kotirovkalari va chakana narxlar «Muhim tovarlar» bo‘limida.'
        }
        action={
          filters.synthetic ? undefined : (
            <Link variant="standalone" href="/tovarlar">
              Muhim tovarlarga o‘tish
            </Link>
          )
        }
      />
    )
  } else {
    main = (
      <div className={styles.columns}>
        <div className={styles.column}>
          <EventsPanel dataset={dataset} synthetic={filters.synthetic} />
          <EpisodesPanel dataset={dataset} synthetic={filters.synthetic} freshness={freshness} />
        </div>
        <div className={styles.column}>
          <LeadsPanel dataset={dataset} synthetic={filters.synthetic} />
          <EconomyPanel />
        </div>
      </div>
    )
  }

  return (
    <div className={styles.page}>
      <PageHeader
        title="Monitoring markazi"
        description="So‘nggi narx hodisalari, davom etayotgan o‘sish epizodlari va maʼlumotlarning yangiligi. Signallar tahlilchi uchun yo‘nalish, huquqbuzarlik xulosasi emas."
        actions={
          eligible.length > 1 ? (
            <Select
              label="Maʼlumotlar to‘plami"
              options={eligible.map((d) => ({ id: d.dataset_id, label: d.label }))}
              selectedKey={dataset?.dataset_id ?? null}
              onSelectionChange={(key) => key !== null && update({ dataset: String(key) })}
              className={styles.datasetSelect}
            />
          ) : undefined
        }
        meta={
          dataset ? (
            <span className={styles.meta}>
              <DataClassBadge value={dataset.data_class} />
              <span>
                {dataset.label} · {formatDate(dataset.coverage_start)} – {formatDate(dataset.coverage_end)}
              </span>
              <AsOf date={dataset.coverage_end} freshness={freshness} />
            </span>
          ) : undefined
        }
      />
      {dataset && <StaleNotice freshness={freshness} label={dataset.label} />}
      {filters.synthetic && (
        <Notice tone="warning" title={SYNTHETIC_REGISTRY_LABEL}>
          Hodisalar va epizodlar tashkilotchining sintetik namunasidan hisoblangan. Bu bozor yoki chakana narxlar emas.
        </Notice>
      )}
      {main}
      <FreshnessPanel datasets={datasetsQ.data ?? []} synthetic={filters.synthetic} />
    </div>
  )
}

function EventsPanel({ dataset, synthetic }: { dataset: SurveillanceDataset; synthetic: boolean }) {
  const { can } = useAuth()
  const allowed = can('signals.read')
  const signalsQ = useSignals(allowed ? { dataset_id: dataset.dataset_id, limit: EVENTS, offset: 0 } : null)
  const columns: TableColumn<SurveillanceSignal>[] = [
    { id: 'date', header: 'Sana', cell: (s) => formatDate(s.end_date), width: '7rem' },
    {
      id: 'event',
      header: 'Hodisa',
      isRowHeader: true,
      cell: (s) => {
        const href = signalHref(s, dataset.dataset_id, synthetic)
        return (
          <span className={styles.stack}>
            {href ? <Link href={href}>{s.title}</Link> : s.title}
            <span className={styles.muted}>
              {[s.entity_label, seriesLabel(dataset, s.product_key, s.price_type)].filter(Boolean).join(' · ')}
            </span>
          </span>
        )
      },
    },
    { id: 'tier', header: 'Ustuvorlik', cell: (s) => <PriorityBadge tier={s.priority_tier} /> },
  ]
  return (
    <Section title="So‘nggi narx hodisalari" description="Kuzatuv qoidalari aniqlagan eng so‘nggi signallar.">
      {!allowed ? (
        <Notice tone="info" title="Signallarni ko‘rish uchun ruxsat kerak">
          Bu bo‘lim <code>signals.read</code> ruxsati bor foydalanuvchilarga ko‘rinadi.
        </Notice>
      ) : signalsQ.isPending ? (
        <Skeleton shape="block" height="14rem" />
      ) : signalsQ.isError ? (
        <ErrorState
          headingLevel={3}
          title="Signallar yuklanmadi"
          description={problemMessage(signalsQ.error)}
          onRetry={() => signalsQ.refetch()}
          isRetrying={signalsQ.isFetching}
        />
      ) : (
        <>
          <Table
            caption="So‘nggi narx hodisalari"
            hideCaption
            columns={columns}
            rows={signalsQ.data.items}
            getRowId={(s) => s.id}
            emptyMessage="Bu to‘plamda hozircha signal yo‘q."
          />
          {(signalsQ.data.total ?? 0) > signalsQ.data.items.length && (
            <p className={styles.muted}>
              {signalsQ.data.items.length} / {signalsQ.data.total} ko‘rsatilgan.{' '}
              <Link href={`/uzex?dataset=${encodeURIComponent(dataset.dataset_id)}${synthetic ? '&eval=1' : ''}`}>UZEX kuzatuvida ochish</Link>
            </p>
          )}
        </>
      )}
    </Section>
  )
}

function EpisodesPanel({
  dataset,
  synthetic,
  freshness,
}: {
  dataset: SurveillanceDataset
  synthetic: boolean
  freshness: FreshnessOut | undefined
}) {
  const stale = freshness?.status === 'stale'
  const episodesQ = useEpisodes({ dataset_id: dataset.dataset_id, status: 'ongoing', limit: EPISODES, offset: 0 })
  const columns: TableColumn<Episode>[] = [
    {
      id: 'entity',
      header: 'Korxona · tovar',
      isRowHeader: true,
      cell: (e) => (
        <span className={styles.stack}>
          <Link href={episodeHref(e, synthetic)}>{e.entity_label}</Link>
          <span className={styles.muted}>{seriesLabel(dataset, e.product_key, e.price_type)}</span>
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
          <Link href={`${episodeHref(e, synthetic)}#dalil`} aria-label={`Jami R ${formatPercent(e.cumulative_pct, 2)}: manba dalillari`}>
            {formatPercent(e.cumulative_pct, 2)}
          </Link>
          <AsOf date={e.end_date} freshness={freshness} />
        </span>
      ),
    },
  ]
  return (
    <Section
      // A stale source's open episodes are its last state, not a current headline.
      title={stale ? 'Maʼlumot oxirida ochiq qolgan o‘sish epizodlari' : 'Davom etayotgan o‘sish epizodlari'}
      description={
        // Ongoing = not closed by the end of the data: the panel states that date, so it does not read as today.
        `${dataset.coverage_end ? `Holat: ${formatDate(dataset.coverage_end)} (maʼlumot oxiri). ` : ''}` +
        'R = 100 × (oxirgi narx / epizoddan oldingi narx − 1), kunlik foizlar yig‘indisi emas.'
      }
    >
      {episodesQ.isPending ? (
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
        <>
          <Table
            caption="Davom etayotgan o‘sish epizodlari"
            hideCaption
            columns={columns}
            rows={episodesQ.data.items}
            getRowId={(e) => e.id}
            emptyMessage="Maʼlumot oxirida davom etayotgan o‘sish epizodi yo‘q."
          />
          {(episodesQ.data.total ?? 0) > episodesQ.data.items.length && (
            <p className={styles.muted}>
              {episodesQ.data.items.length} / {episodesQ.data.total} ko‘rsatilgan.
            </p>
          )}
        </>
      )}
    </Section>
  )
}

function LeadsPanel({ dataset, synthetic }: { dataset: SurveillanceDataset; synthetic: boolean }) {
  const { can } = useAuth()
  const allowed = can('signals.read')
  const leadsQ = useSignals(allowed ? { dataset_id: dataset.dataset_id, tier: 'high', limit: LEADS, offset: 0 } : null)
  return (
    <Section
      title="Tekshiruv ustuvorliklari"
      description="Yuqori ustuvorlikdagi signallar. Ustuvorlik — tartib, ehtimollik emas."
    >
      {!allowed ? (
        <p className={styles.muted}>Signallarni ko‘rish uchun ruxsat kerak.</p>
      ) : leadsQ.isPending ? (
        <Skeleton shape="block" height="10rem" />
      ) : leadsQ.isError ? (
        <ErrorState
          headingLevel={3}
          title="Ustuvorliklar yuklanmadi"
          description={problemMessage(leadsQ.error)}
          onRetry={() => leadsQ.refetch()}
          isRetrying={leadsQ.isFetching}
        />
      ) : leadsQ.data.items.length === 0 ? (
        <p className={styles.muted}>Yuqori ustuvorlikdagi signal yo‘q.</p>
      ) : (
        <ol className={styles.leads}>
          {leadsQ.data.items.map((s) => {
            const href = signalHref(s, dataset.dataset_id, synthetic)
            return (
              <li key={s.id}>
                <span className={styles.stack}>
                  {href ? <Link href={href}>{s.title}</Link> : <span>{s.title}</span>}
                  <span className={styles.muted}>
                    {[s.entity_label, seriesLabel(dataset, s.product_key), `${formatDate(s.start_date)} – ${formatDate(s.end_date)}`]
                      .filter(Boolean)
                      .join(' · ')}
                  </span>
                  <span className={styles.recommendation}>{s.recommendation_uz}</span>
                </span>
              </li>
            )
          })}
        </ol>
      )}
    </Section>
  )
}

function EconomyPanel() {
  const today = todayIso()
  const usdQ = useFactor({ factor_id: 'usd_uzs', date_from: daysBefore(today, FACTOR_DAYS), freq: 'day' })
  const ratesQ = useReferenceRates(CBU_BASE_RATE)
  const usd = usdQ.data
  const chart = usd ? seriesChart(usd, 'usd_uzs', 'Kurs') : null
  const last = lastObservation(usd)
  const rate = ratesQ.data ? rateOn(ratesQ.data, today) : undefined
  // The requirement that uses the base rate as its threshold: its window and clause come from the stored legal text.
  const requirementsQ = useRequirements()
  const requirement = requirementsQ.data?.find((r) => r.parameters.threshold_rate_id === CBU_BASE_RATE)
  return (
    <Section title="Iqtisodiy ko‘rsatkichlar" description="Markaziy bankning rasmiy kursi va asosiy stavkasi.">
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
    </Section>
  )
}

function FreshnessPanel({ datasets, synthetic }: { datasets: readonly SurveillanceDataset[]; synthetic: boolean }) {
  const shown = eligibleDatasets(datasets, synthetic)
  const runsQ = useRunsByDataset(shown.map((d) => d.dataset_id))
  const rows = shown.map((d, i) => ({ dataset: d, runs: runsQ[i] }))
  const columns: TableColumn<(typeof rows)[number]>[] = [
    {
      id: 'dataset',
      header: 'Maʼlumotlar to‘plami',
      isRowHeader: true,
      cell: ({ dataset }) => (
        <span className={styles.stack}>
          <span>{dataset.label}</span>
          <SourceLink url={dataset.source_url} />
        </span>
      ),
    },
    { id: 'class', header: 'Maʼlumot sinfi', cell: ({ dataset }) => <DataClassBadge value={dataset.data_class} size="sm" /> },
    {
      id: 'coverage',
      header: 'Kuzatuv davri',
      cell: ({ dataset }) => `${formatDate(dataset.coverage_start)} – ${formatDate(dataset.coverage_end)}`,
    },
    {
      id: 'run',
      header: 'Oxirgi hisob-kitob',
      cell: ({ runs }) => {
        if (!runs || runs.isPending) return <Skeleton shape="text" width="8rem" />
        if (runs.isError) return <span className={styles.muted}>{problemMessage(runs.error)}</span>
        const run = latestRun(runs.data)
        if (!run) return <span className={styles.muted}>Hali hisoblanmagan</span>
        const status = RUN_STATUS[run.status]
        return (
          <span className={styles.stack}>
            <Badge size="sm" tone={status.tone} icon={status.icon}>
              {status.label}
            </Badge>
            <span className={styles.muted}>
              {run.finished_at ? formatDate(run.finished_at) : run.started_at ? `${formatDate(run.started_at)} dan` : ''}
              {Object.keys(run.rule_versions).length ? ` · ${Object.keys(run.rule_versions).length} qoida` : ''}
            </span>
          </span>
        )
      },
    },
  ]
  if (!shown.length) return null
  return (
    <Section
      title="Maʼlumot yangiligi va sinflari"
      description="Har bir to‘plam o‘z sinfi bilan alohida ko‘rsatiladi; sinflar bitta tahlilda aralashtirilmaydi."
      actions={<Link href="/manbalar">Manbalar va metodologiya</Link>}
    >
      <Table caption="Maʼlumot yangiligi" hideCaption columns={columns} rows={rows} getRowId={(r) => r.dataset.dataset_id} />
    </Section>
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
