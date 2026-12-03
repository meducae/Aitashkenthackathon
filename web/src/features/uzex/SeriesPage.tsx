/**
 * Enterprise price series and episode analysis (/uzex/:entityId). Opened from the matrix: the series chart with every
 * episode band, the episode list, and for the selected episode the before and after prices, the cumulative R with its
 * formula, the rule and threshold that produced it, overlapping signals and the evidence rows with their source
 * observation ids. A full analytical page, not a modal.
 */
import { useEffect, useMemo, useState } from 'react'
import { useLocation, useParams, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { PriceChart } from '../../charts/PriceChart'
import type { ChartKind, Range } from '../../workspace/terminal/state'
import {
  Badge,
  Breadcrumbs,
  Button,
  EmptyState,
  ErrorState,
  Link,
  Notice,
  PageHeader,
  Section,
  Skeleton,
} from '../../design-system/components'
import { formatDate, formatDecimalString, formatNumber, formatPercent } from '../../lib/format'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { OBSERVED_FAMILY, isDataClass } from '../shared/dataClass'
import { useDatasets, useEnterpriseSeries, useOpenCasesForSignals, useRules } from './api'
import { EPISODE_MODES } from './filters'
import { explanationHref, jumpHref } from './jumpModel'
import { HypothesisEntry } from '../hypotheses/entry'
import { STATUS_LABEL, formatPrice } from './matrixModel'
import { flagLabels, formatSignalValue, signalFieldLabel, signalKindLabel } from './present'
import { boundOrder, evidencePoints, focusDay, pairedPriceType, pickEpisode, rulesForEpisode, signalsForEpisode, zoomWindow } from './seriesModel'
import { type BoundRow, SignalSummary } from './SignalSummary'
import { SignalCard } from './SignalCard'
import type { EnterpriseSeries, Episode, MonitoringRule, SourcePage, SurveillanceSignal } from './types'
import { AsOf } from '../shared/AsOf'
import { EvidencePanel } from '../shared/EvidencePanel'
import { episodeEvidence } from '../shared/evidence'
import { freshnessOf, type FreshnessOut, useFreshness, useLineages } from '../shared/sourcesApi'
import styles from './SeriesPage.module.css'
import { OpenAnalystLink } from '../analyst/OpenAnalyst'
import { useObservationDatasets, useUnits } from '../dna/api'
import { datasetsForMode, tableRecords, unitHref } from '../dna/model'

const FREQUENCY: Record<string, string> = { day: 'kunlik', week: 'haftalik', month: 'oylik' }

/**
 * The enterprise's price series on PriceChart (directive 11 §10): observed trading days (non-trading days are not on
 * the axis; a trading day without an observation is a gap), its increase episodes as shaded regions with the selected
 * one stronger, the selected episode's previous price as a level, and its signals as markers. A drill-down to an
 * episode opens on its window; both ends are always stated in the caption.
 */
/** Observed trading days as chart points; a trading day without an observation is a gap (null), never filled. */
const chartPoints = (points: EnterpriseSeries['points']) =>
  points
    .filter((p) => p.status !== 'non_trading')
    .map((p) => ({ time: p.date, value: p.status === 'observed' && p.price != null ? Number(p.price) : null }))

function SeriesChart({
  series,
  seriesName,
  paired,
  selected,
  focus,
}: {
  series: EnterpriseSeries
  /** The price type's label (e.g. "Minimal narx"), not its code. */
  seriesName: string
  /** The other bound of the same contract (maximum beside minimum), drawn as a second labelled line. */
  paired?: { label: string; series: EnterpriseSeries }
  selected: Episode | undefined
  focus: boolean
}) {
  const [kind, setKind] = useState<ChartKind | null>(null)
  const [interval, setInterval] = useState<Range | null>(null)
  const points = useMemo(() => chartPoints(series.points), [series.points])
  const pairedPoints = useMemo(() => (paired ? chartPoints(paired.series.points) : null), [paired])
  const zoom = focus && selected && !interval ? zoomWindow(points.map((p) => p.time), selected) : undefined
  return (
    <PriceChart
      title={`${series.entity_label} · ${seriesName}${paired ? ` va ${paired.label}` : ''}`}
      showTitle={false}
      series={[
        { id: 'price', label: seriesName, role: 'primary', points },
        ...(paired && pairedPoints ? [{ id: paired.series.price_type, label: paired.label, role: 'comparison' as const, points: pairedPoints }] : []),
      ]}
      unit={series.price_unit_label || null}
      disclosure={{ source: series.context.dataset_label, frequency: (series.frequency && FREQUENCY[series.frequency]) || 'davriylik ko‘rsatilmagan' }}
      episodes={series.episodes.map((ep) => ({
        id: ep.episode_key,
        from: ep.before_date,
        to: ep.end_date,
        label: `O‘sish epizodi: R ${formatPercent(ep.cumulative_pct, 2)}`,
      }))}
      selectedEpisode={selected?.episode_key ?? null}
      levels={selected ? [{ id: 'before', label: 'Oldingi narx', value: Number(selected.before_price) }] : []}
      markers={series.signals.map((s) => ({ id: `signal:${s.id}`, time: s.end_date, kind: 'signal' as const, label: s.title }))}
      kind={kind}
      onKindChange={setKind}
      interval={interval}
      from={zoom?.startValue ?? null}
      to={zoom?.endValue ?? null}
      onIntervalChange={setInterval}
      height={320}
    />
  )
}

function RuleBlock({ rules, episode }: { rules: readonly MonitoringRule[]; episode: Episode }) {
  const matched = rulesForEpisode(rules, episode)
  if (!matched.length) {
    return (
      <p className={styles.muted}>
        Qoida versiyasi: {episode.rule_version} (qoida tavsifi ro‘yxatda topilmadi).
      </p>
    )
  }
  return (
    <ul className={styles.rules}>
      {matched.map((rule) => (
        <li key={`${rule.rule_id}@${rule.version}`}>
          <p className={styles.ruleTitle}>
            {rule.description_uz} <span className={styles.muted} title={`${rule.rule_id}@${rule.version}`}>· {signalKindLabel(rule.rule_id) === rule.rule_id ? 'qoida' : signalKindLabel(rule.rule_id)}, versiya {rule.version}</span>
          </p>
          <p className={styles.params}>
            {Object.entries(rule.params).map(([k, v]) => (
              <span key={k} title={k}>
                {signalFieldLabel(k)}: {typeof v === 'boolean' ? (v ? 'ha' : 'yo‘q') : formatSignalValue(k, v)}
              </span>
            ))}
          </p>
          {rule.legal_basis && <p className={styles.muted}>Asos: {rule.legal_basis}</p>}
        </li>
      ))}
    </ul>
  )
}

function EpisodeAnalysis({
  series,
  episode,
  rules,
  unit,
  freshness,
}: {
  series: EnterpriseSeries
  episode: Episode
  rules: readonly MonitoringRule[]
  unit: string
  freshness: FreshnessOut | undefined
}) {
  const evidence = evidencePoints(series.points, episode)
  const signals = signalsForEpisode(series.signals, episode)
  const inEpisode = new Set(episode.observation_ids)
  const mode = EPISODE_MODES.find((m) => m.id === episode.mode)
  return (
    <div className={styles.analysis}>
      <div className={styles.keyFigures}>
        <div>
          <p className={styles.kLabel}>Oldingi narx · {formatDate(episode.before_date)}</p>
          <p className={styles.kValue}>{formatPrice(episode.before_price, unit)}</p>
        </div>
        <div>
          <p className={styles.kLabel}>Oxirgi narx · {formatDate(episode.end_date)}</p>
          <p className={styles.kValue}>{formatPrice(episode.end_price, unit)}</p>
        </div>
        <div>
          <p className={styles.kLabel}>Jami o‘sish R</p>
          <p className={styles.kValue}>{formatPercent(episode.cumulative_pct, 2)}</p>
          <AsOf date={episode.end_date} freshness={freshness} />
        </div>
        <div>
          <p className={styles.kLabel}>O‘sishlar</p>
          <p className={styles.kValue}>{formatNumber(episode.increases)}</p>
        </div>
      </div>
      <p className={styles.formula}>
        Epizod jami R, {formatDate(episode.before_date)} → {formatDate(episode.end_date)}: R = 100 × (P<sub>oxirgi</sub> /
        P<sub>oldingi</sub> − 1) = 100 × ({formatDecimalString(episode.end_price, 0)} /{' '}
        {formatDecimalString(episode.before_price, 0)} − 1) = <strong>{formatPercent(episode.cumulative_pct, 2)}</strong>. Kunlik
        foizlar yig‘indisi emas.
      </p>
      <dl className={styles.facts}>
        <div>
          <dt>Boshlanish</dt>
          <dd>{formatDate(episode.start_date)}</dd>
        </div>
        <div>
          <dt>Holat</dt>
          <dd>
            <Badge size="sm" tone={episode.status === 'ongoing' ? 'warning' : 'neutral'} icon={episode.status === 'ongoing' ? 'hourglass' : 'check'}>
              {episode.status === 'ongoing' ? 'Davom etmoqda' : 'Yopilgan'}
            </Badge>
          </dd>
        </div>
        <div>
          <dt>Kuzatilgan kunlar</dt>
          <dd>{formatNumber(episode.observed_days)}</dd>
        </div>
        <div>
          <dt>Kalendar kunlari</dt>
          <dd>{formatNumber(episode.calendar_days)}</dd>
        </div>
        <div>
          <dt>Kuzatuvsiz savdo kunlari</dt>
          <dd>{formatNumber(episode.missing_trading_days)}</dd>
        </div>
        <div>
          <dt>Epizod rejimi</dt>
          <dd>{mode?.label ?? episode.mode}</dd>
        </div>
      </dl>

      <section aria-labelledby="rule-h">
        <h3 id="rule-h" className={styles.subTitle}>
          Qoida va chegara
        </h3>
        <RuleBlock rules={rules} episode={episode} />
      </section>

      <section aria-labelledby="sig-h">
        <h3 id="sig-h" className={styles.subTitle}>
          Shu davrdagi signallar ({signals.length})
        </h3>
        {signals.length ? (
          <div className={styles.signals}>
            {signals.map((s) => (
              <SignalCard
                key={s.signal_key}
                signal={s}
                showEvidence
                actions={
                  <>
                    <SignalCase signal={s} datasetId={series.context.dataset_id} seriesSignals={series.signals} />
                    {s.product_key && (
                      <Link
                        variant="standalone"
                        href={explanationHref({ ...s, product_key: s.product_key, dataset_id: series.context.dataset_id })}
                      >
                        Narx izohi
                      </Link>
                    )}
                  </>
                }
              />
            ))}
          </div>
        ) : (
          <p className={styles.muted}>Bu epizod oynasida signal yo‘q.</p>
        )}
      </section>

      <section aria-labelledby="ev-h">
        <h3 id="ev-h" className={styles.subTitle}>
          Dalil qatorlari ({evidence.length})
        </h3>
        <div className={styles.tableScroll}>
          <table className={styles.table}>
            <caption className={styles.srOnly}>Epizod dalil qatorlari</caption>
            <thead>
              <tr>
                <th scope="col">Sana</th>
                <th scope="col">Holat</th>
                <th scope="col" className={styles.num}>
                  {unit ? `Narx, ${unit}` : 'Narx'}
                </th>
                <th scope="col" className={styles.num}>
                  r, %
                </th>
                <th scope="col" className={styles.num}>
                  O‘zgarish
                </th>
                <th scope="col">Belgilar</th>
                <th scope="col">Manba kuzatuvlari</th>
              </tr>
            </thead>
            <tbody>
              {evidence.map((p) => {
                const used = (p.observation_ids ?? []).some((id) => inEpisode.has(id))
                return (
                  <tr key={p.date} data-used={used || undefined}>
                    <th scope="row">
                      {formatDate(p.date)}
                      {p.date === episode.before_date ? <span className={styles.muted}> · oldingi</span> : null}
                    </th>
                    <td>{STATUS_LABEL[p.status]}</td>
                    <td className={styles.num}>{formatPrice(p.price)}</td>
                    <td className={styles.num}>{formatPercent(p.change_pct, 2)}</td>
                    <td className={styles.num}>{p.change_abs ? formatDecimalString(p.change_abs, 0) : '–'}</td>
                    <td>{flagLabels(p.flags)}</td>
                    {/* The stored observations by count; their file, line and raw row are in «Manba dalillari» below. */}
                    <td>{p.observation_ids?.length ? <span title={p.observation_ids.join(', ')}>{formatNumber(p.observation_ids.length)} ta</span> : '–'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

/** The episode's rows traced to their stored file, line and raw row (GET /sources/lineage), with the formula. */
function EpisodeLineage({ episode, points, sourceUrl }: { episode: Episode; points: EnterpriseSeries['points']; sourceUrl: string | null }) {
  const observationIds = evidencePoints(points, episode).flatMap((p) => p.observation_ids ?? [])
  const lineagesQ = useLineages(episode.dataset_id, observationIds)
  const failed = lineagesQ.find((q) => q.isError)
  const lineages = lineagesQ.flatMap((q) => (q.data ? [q.data] : []))
  const isPending = lineagesQ.some((q) => q.isPending)
  const evidence =
    !isPending && !failed
      ? episodeEvidence(episode, lineages, sourceUrl, {
          price: (v) => formatDecimalString(v, 0),
          percent: (v) => formatPercent(v, 2),
        })
      : undefined
  return (
    <EvidencePanel
      id="dalil"
      evidence={evidence}
      isPending={isPending}
      error={failed?.error}
      onRetry={() => lineagesQ.forEach((q) => q.isError && q.refetch())}
    />
  )
}

/**
 * The enterprise's Market DNA profile, only where dna can show one (directive 14 §9): a seller-level dataset of an
 * allowed class (observed, or the synthetic sample in evaluation mode only) in which dna lists this enterprise as a
 * unit. Otherwise the reason, in plain words.
 */
function MarketDnaLink({
  entityId,
  datasetId,
  productKey,
  priceType,
  synthetic,
}: {
  entityId: string
  datasetId: string
  productKey: string
  priceType: string
  synthetic: boolean
}) {
  const datasetsQ = useObservationDatasets()
  const dataset = datasetsQ.data?.find((d) => d.dataset_id === datasetId)
  const eligible = dataset ? datasetsForMode([dataset], synthetic).length > 0 : false
  const unitsQ = useUnits(eligible ? datasetId : null, productKey)
  if (datasetsQ.isPending || (eligible && unitsQ.isPending)) return <Skeleton shape="text" width="12rem" />
  const failed = datasetsQ.isError ? datasetsQ.error : eligible && unitsQ.isError ? unitsQ.error : null
  if (failed) return <p className={styles.muted}>Bozor DNKsi profili tekshirilmadi: {problemMessage(failed)}</p>
  const listed = eligible && tableRecords(unitsQ.data, 'units').some((u) => String(u.entity_id) === entityId)
  if (!listed) {
    return <p className={styles.muted}>Bozor DNKsi profili yo‘q: ochiq birja ma’lumotida bu korxonaning o‘z narx qatori yo‘q.</p>
  }
  return (
    <Link variant="standalone" href={`${unitHref(entityId, datasetId, productKey, synthetic)}&price_type=${encodeURIComponent(priceType)}`}>
      Bozor DNKsi profili
    </Link>
  )
}

/** The source's own pages for the episode's contract and days, as the server returns them (never built here). */
function SourcePages({ pages }: { pages: readonly SourcePage[] }) {
  if (!pages.length) return <p className={styles.muted}>Manba sahifasi saqlanmagan.</p>
  return (
    <ul className={styles.sourcePages}>
      {pages.map((p) => (
        <li key={p.url}>
          <a href={p.url} target="_blank" rel="noreferrer noopener">
            Shartnoma {p.contract_id}: manba sahifasida ochish
          </a>
          <span className={styles.muted}> {p.url}</span>
        </li>
      ))}
    </ul>
  )
}

export default function SeriesPage() {
  const { entityId } = useParams()
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const dataset = params.get('dataset')
  const product = params.get('product')
  const priceType = params.get('price_type')
  const query = dataset && product && priceType ? { dataset_id: dataset, product_key: product, price_type: priceType } : null

  const seriesQ = useEnterpriseSeries(entityId, query)
  const rulesQ = useRules()
  const datasetsQ = useDatasets()
  const datasetMeta = datasetsQ.data?.find((d) => d.dataset_id === dataset)
  const freshnessQ = useFreshness()
  const freshness = freshnessOf(freshnessQ.data, dataset ?? undefined)
  const series = seriesQ.data
  const selected = series ? pickEpisode(series.episodes, params.get('episode'), params.get('date')) : undefined
  const unit = series?.price_unit_label ?? ''
  // The product's name for titles: the dataset's label for its key, else the series' specification (never the raw key).
  const productLabel = datasetMeta?.products.find((p) => p.product_key === product)?.label ?? series?.spec_label ?? ''
  // The dataset's label for a price type, as a heading starts ("maksimal narx" → "Maksimal narx"); never the code.
  const typeLabel = (type: string) => {
    const label = datasetMeta?.price_types.find((p) => p.price_type === type)?.label_uz
    return label ? label.charAt(0).toUpperCase() + label.slice(1) : type
  }
  const priceTypeLabel = series ? typeLabel(series.price_type) : ''
  // The other bound of the same contract (directive 12 §3), only where the dataset offers it.
  const pairedType = pairedPriceType(priceType, datasetMeta?.price_types.map((p) => p.price_type) ?? [])
  const pairedQ = useEnterpriseSeries(entityId, query && pairedType ? { ...query, price_type: pairedType } : null)
  const back = (location.state as { back?: string } | null)?.back ?? `/uzex${dataset ? `?dataset=${encodeURIComponent(dataset)}` : ''}`

  useEffect(() => {
    document.title = series ? `${series.entity_label} · UZEX kuzatuvi` : 'Korxona narx qatori'
  }, [series])

  const select = (ep: Episode) => {
    const next = new URLSearchParams(params)
    next.set('episode', ep.episode_key)
    next.delete('date')
    setParams(next, { replace: true, state: location.state })
  }

  const crumbs = <Breadcrumbs items={[{ label: 'UZEX kuzatuvi', href: back }, { label: series?.entity_label ?? entityId ?? '' }]} />

  if (!query) {
    return (
      <div className={styles.page}>
        {crumbs}
        <EmptyState
          headingLevel={1}
          icon="chart2"
          title="Narx qatori tanlanmagan"
          description="Bu sahifa matritsadan ochiladi: maʼlumotlar to‘plami, tovar va narx turi havolada bo‘lishi kerak."
        />
      </div>
    )
  }
  if (seriesQ.isPending) {
    return (
      <div className={styles.page} role="status" aria-label="Narx qatori yuklanmoqda">
        {crumbs}
        <Skeleton shape="block" height="4rem" />
        <Skeleton shape="block" height="20rem" />
      </div>
    )
  }
  if (seriesQ.isError || !series) {
    return (
      <div className={styles.page}>
        {crumbs}
        <ErrorState
          title="Narx qatori yuklanmadi"
          description={problemMessage(seriesQ.error)}
          onRetry={() => seriesQ.refetch()}
          isRetrying={seriesQ.isFetching}
        />
      </div>
    )
  }

  const blocked = series.context.provenance === 'synthetic_evaluation' && params.get('eval') !== '1'
  if (blocked) {
    return (
      <div className={styles.page}>
        {crumbs}
        <Notice tone="warning" title="Sintetik baholash maʼlumoti">
          Bu qator faqat sintetik baholash rejimida ko‘rsatiladi. Matritsada rejimni yoqing.
        </Notice>
      </div>
    )
  }

  const synthetic = params.get('eval') === '1'
  const day = focusDay(params.get('date'), selected, series.points)
  const paired = pairedType && pairedQ.data ? { label: typeLabel(pairedType), series: pairedQ.data } : undefined
  const bounds: BoundRow[] = [
    { priceType: series.price_type, label: priceTypeLabel, points: series.points, isPending: false, error: null },
    ...(pairedType
      ? [{ priceType: pairedType, label: typeLabel(pairedType), points: pairedQ.data?.points, isPending: pairedQ.isPending, error: pairedQ.error }]
      : []),
  ].sort((a, b) => boundOrder(a.priceType, b.priceType))
  // The selected episode's pages on the source, as the server returns them ([]: no page URL is stored).
  const sourcePages = selected ? (selected.source_pages ?? []) : undefined

  return (
    <div className={styles.page}>
      {crumbs}
      <PageHeader
        title={series.entity_label}
        actions={
          <OpenAnalystLink
            context={{ kind: 'price_movement', dataset_id: series.context.dataset_id, product_key: product, price_type: priceType, entity: entityId ?? null }}
          />
        }
        eyebrow={`${series.spec_label} · ${priceTypeLabel} · ${series.price_unit_label}`}
        description="Kunlik narx qatori, o‘sish epizodlari va dalillari."
        details={<p>Signallar tahlil uchun yo‘nalish, huquqbuzarlik xulosasi emas.</p>}
        meta={
          <span className={styles.meta}>
            <DataClassBadge value={series.context.provenance} />
            {/* Owners are shown for observed sources only; sample and simulated sellers appear as codes alone. */}
            {OBSERVED_FAMILY.has(series.context.provenance) && (
              <Badge size="sm" icon={series.owner_verified ? 'verified' : 'question'}>
                {series.owner_id ? `Egasi: ${series.owner_id}` : 'Egasi ko‘rsatilmagan'}
                {series.owner_verified ? ' · tasdiqlangan' : ' · tasdiqlanmagan'}
              </Badge>
            )}
            <span>
              {series.context.dataset_label} · {formatDate(series.context.coverage_start)} – {formatDate(series.context.coverage_end)}
            </span>
            {/* The series' own latest observation, and its source's freshness. */}
            <AsOf date={series.points.findLast((p) => p.status === 'observed')?.date} freshness={freshness} />
            <SourceLink url={datasetMeta?.source_url} />
          </span>
        }
      />
      <NonObservedNotice value={series.context.provenance} datasetLabel={series.context.dataset_label} />

      <SignalSummary
        entityLabel={series.entity_label}
        productLabel={productLabel}
        unit={unit}
        day={day}
        ownType={series.price_type}
        rows={bounds}
        sourcePages={sourcePages}
      />

      <Section
        title={paired ? 'Minimal va maksimal narx' : 'Narx qatori'}
        description="Bo‘yalgan oraliqlar: o‘sish epizodlari (oldingi kundan oxirigacha). Uzilishlar: kuzatuvsiz savdo kunlari, to‘ldirilmaydi."
      >
        <div className={styles.panel}>
          {series.points.length ? (
            <SeriesChart
              series={series}
              seriesName={priceTypeLabel}
              paired={paired}
              selected={selected}
              focus={Boolean(params.get('episode') || params.get('date'))}
            />
          ) : (
            <p className={styles.muted}>Bu qatorda kuzatuv yo‘q.</p>
          )}
        </div>
        {pairedType && pairedQ.isError && (
          <p className={styles.muted}>
            {typeLabel(pairedType)} qatori yuklanmadi: {problemMessage(pairedQ.error)}
          </p>
        )}
      </Section>

      <Section
        title="Kuzatilgan harakat"
        description="Qoida bo‘yicha aniqlangan o‘sish epizodlari, ularning hisobi va signallari."
        actions={
          selected && (
            <span className={styles.sectionActions}>
              {/* The same days for every seller of this product and price type, side by side (the episode jump). */}
              <Link variant="standalone" href={jumpHref(selected, synthetic)}>
                Shu kunlarda barcha sotuvchilar
              </Link>
              <HypothesisEntry
                scope={{
                  title: `${series.entity_label} · ${productLabel}: ${formatDate(selected.start_date)} – ${formatDate(selected.end_date)} narx epizodi`,
                  summary: `R ${formatPercent(selected.cumulative_pct, 2)} (${formatPrice(selected.before_price)} → ${formatPrice(selected.end_price, unit)}), ${selected.increases} ta ketma-ket o‘sish; qoida ${selected.rule_version}.`,
                  dataset_id: series.context.dataset_id,
                  product_key: selected.product_key,
                  period_start: selected.start_date,
                  period_end: selected.end_date,
                  data_class: series.context.provenance,
                }}
              />
            </span>
          )
        }
      >
        <div className={styles.part}>
          <h3 className={styles.subTitle}>Epizodlar ({series.episodes.length})</h3>
          {series.episodes.length === 0 ? (
            <p className={styles.muted}>Bu qatorda qoidalar bo‘yicha o‘sish epizodi topilmadi.</p>
          ) : (
            <div className={styles.tableScroll}>
              <table className={styles.table}>
                <caption className={styles.srOnly}>O‘sish epizodlari</caption>
                <thead>
                  <tr>
                    <th scope="col">Davr</th>
                    <th scope="col" className={styles.num}>Oldingi → oxirgi narx</th>
                    <th scope="col" className={styles.num}>R</th>
                    <th scope="col" className={styles.num}>O‘sishlar</th>
                    <th scope="col" className={styles.num}>Kuzatuvsiz savdo kunlari</th>
                    <th scope="col">Holat</th>
                    <th scope="col">
                      <span className={styles.srOnly}>Tanlash</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {series.episodes.map((ep) => {
                    const isSelected = ep.episode_key === selected?.episode_key
                    return (
                      <tr key={ep.episode_key} data-selected={isSelected || undefined} aria-current={isSelected ? 'true' : undefined}>
                        <th scope="row">
                          {formatDate(ep.start_date)} – {formatDate(ep.end_date)}
                        </th>
                        <td className={styles.num}>
                          {formatPrice(ep.before_price)} → {formatPrice(ep.end_price, unit)}
                        </td>
                        <td className={styles.num}>{formatPercent(ep.cumulative_pct, 2)}</td>
                        <td className={styles.num}>{ep.increases}</td>
                        <td className={styles.num}>{ep.missing_trading_days}</td>
                        <td>{ep.status === 'ongoing' ? 'Davom etmoqda' : 'Yopilgan'}</td>
                        <td>
                          {isSelected ? (
                            <span className={styles.muted}>Tanlangan</span>
                          ) : (
                            <Button size="sm" variant="tertiary" onPress={() => select(ep)}>
                              Tahlil
                            </Button>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
        {selected && (
          <div className={styles.part}>
            <h3 className={styles.subTitle}>
              Epizod tahlili: {formatDate(selected.start_date)} – {formatDate(selected.end_date)}
            </h3>
            <EpisodeAnalysis series={series} episode={selected} rules={rulesQ.data ?? []} unit={unit} freshness={freshness} />
            {rulesQ.isError && <p className={styles.muted}>Qoidalar ro‘yxati yuklanmadi: {problemMessage(rulesQ.error)}</p>}
          </div>
        )}
        {series.signals.length > 0 && (
          <div className={styles.part}>
            <h3 className={styles.subTitle}>Qatorning barcha signallari ({series.signals.length})</h3>
            <div className={styles.signals}>
              {series.signals.map((s) => (
                <SignalCard
                  key={s.signal_key}
                  signal={s}
                  headingLevel={4}
                  showEvidence
                  actions={
                    <>
                      <SignalCase signal={s} datasetId={series.context.dataset_id} seriesSignals={series.signals} />
                      {s.product_key && (
                        <Link
                          variant="standalone"
                          href={explanationHref({ ...s, product_key: s.product_key, dataset_id: series.context.dataset_id })}
                        >
                          Narx izohi
                        </Link>
                      )}
                    </>
                  }
                />
              ))}
            </div>
          </div>
        )}
      </Section>

      <Section title="Ehtimoliy izoh" description="Mumkin bo‘lgan sabablar: tekshirish uchun yo‘nalish, isbotlangan xulosa emas.">
        <div className={styles.analysis}>
          {selected ? (
            <p>
              <Link variant="standalone" href={explanationHref(selected)}>
                Narx izohi
              </Link>{' '}
              <span className={styles.muted}>— shu epizod oynasida narxni tushuntiruvchi omillar va ularning hissasi.</span>
            </p>
          ) : (
            <p className={styles.muted}>Narx izohi epizod tanlanganda ochiladi.</p>
          )}
          {entityId && product && priceType && (
            <MarketDnaLink entityId={entityId} datasetId={series.context.dataset_id} productKey={product} priceType={priceType} synthetic={synthetic} />
          )}
        </div>
      </Section>

      <Section title="Tasdiqlovchi hujjat holati" description="Epizod qatorlari saqlangan manba fayli, satri va xom yozuvi bilan solishtiriladi.">
        {selected ? (
          <EpisodeLineage episode={selected} points={series.points} sourceUrl={datasetMeta?.source_url ?? null} />
        ) : (
          <p className={styles.muted}>Epizod tanlanmagan: tasdiqlanadigan qatorlar yo‘q.</p>
        )}
      </Section>

      <Section title="Asl satrlarni ochish" description="Manbaning o‘z sahifasi: shu shartnoma va epizod kunlari.">
        {sourcePages ? <SourcePages pages={sourcePages} /> : <p className={styles.muted}>Epizod tanlanmagan.</p>}
      </Section>
    </div>
  )
}

/**
 * Opening an investigation from a signal: the existing open case, or a new one after confirmation. Every card asks
 * for the open cases of all the series' signals with the same keys, so the page makes one shared lookup (not one per
 * card) and hands each entry its answer.
 */
function SignalCase({ signal, datasetId, seriesSignals }: { signal: SurveillanceSignal; datasetId: string; seriesSignals: readonly SurveillanceSignal[] }) {
  const keys = seriesSignals.map((s) => s.signal_key)
  const cases = useOpenCasesForSignals(keys.includes(signal.signal_key) ? keys : [...keys, signal.signal_key])
  if (cases.pending) return null
  return (
    <HypothesisEntry
      signal={{ id: signal.id, key: signal.signal_key }}
      // A failed shared lookup leaves the entry to look itself up; otherwise it gets the answer (null: no open case).
      existingCase={cases.failed ? undefined : (cases.byKey.get(signal.signal_key) ?? null)}
      scope={{
        title: signal.title,
        summary: signal.recommendation_uz,
        dataset_id: datasetId,
        product_key: signal.product_key,
        period_start: signal.start_date,
        period_end: signal.end_date,
        // The signal's class as stored; an unknown value fixes no class rather than a wrong one.
        data_class: isDataClass(signal.data_class) ? signal.data_class : null,
      }}
    />
  )
}
