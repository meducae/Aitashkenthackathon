/**
 * Enterprise price series and episode analysis (/uzex/:entityId). Opened from the matrix: the series chart with every
 * episode band, the episode list, and for the selected episode the before and after prices, the cumulative R with its
 * formula, the rule and threshold that produced it, overlapping signals and the evidence rows with their source
 * observation ids. A full analytical page, not a modal.
 */
import { useEffect, useMemo } from 'react'
import { useLocation, useParams, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { Chart } from '../../charts/Chart'
import { DATE_LABEL_HALF, xAxisLabelDensity } from '../../charts/axisLabels'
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
import { evidencePoints, pickEpisode, rulesForEpisode, signalsForEpisode, zoomWindow } from './seriesModel'
import { SignalCard } from './SignalCard'
import type { EnterpriseSeries, Episode, MonitoringRule, SurveillanceSignal } from './types'
import { AsOf } from '../shared/AsOf'
import { EvidencePanel } from '../shared/EvidencePanel'
import { episodeEvidence } from '../shared/evidence'
import { freshnessOf, type FreshnessOut, useFreshness, useLineages } from '../shared/sourcesApi'
import styles from './SeriesPage.module.css'

function SeriesChart({
  series,
  seriesName,
  selected,
  focus,
}: {
  series: EnterpriseSeries
  /** The price type's label (e.g. "Minimal narx"), not its code. */
  seriesName: string
  selected: Episode | undefined
  focus: boolean
}) {
  const data = useMemo(
    () =>
      series.points
        .filter((p) => p.status !== 'non_trading')
        .map((p) => [p.date, p.status === 'observed' && p.price != null ? Number(p.price) : null] as const),
    [series.points],
  )
  const zoom = useMemo(() => zoomWindow(data.map((d) => d[0]), focus ? selected : undefined), [data, focus, selected])
  const observed = data.filter((d) => d[1] !== null).length
  return (
    <Chart
      height={320}
      ariaLabel={`${series.entity_label}: ${observed} ta kuzatilgan narx, ${series.episodes.length} ta o‘sish epizodi. Batafsil qiymatlar quyidagi jadvallarda.`}
      deps={[data, seriesName, series.episodes, selected?.episode_key, series.signals, zoom?.startValue, zoom?.endValue]}
      build={(theme, base, size) => ({
        ...base,
        grid: { left: 72, right: DATE_LABEL_HALF, top: 28, bottom: 64 },
        tooltip: {
          ...(base as { tooltip: object }).tooltip,
          trigger: 'axis',
          valueFormatter: (v: unknown) => (typeof v === 'number' ? formatNumber(v) : 'kuzatuv yo‘q'),
        },
        xAxis: {
          id: 'x:date',
          type: 'time',
          axisLine: { lineStyle: { color: theme.axis } },
          // About one date per 88 px of chart width, edge labels kept inside (charts/axisLabels.ts).
          splitNumber: size.labelSlots,
          axisLabel: {
            ...xAxisLabelDensity('time', 0, size.labelSlots).axisLabel,
            color: theme.textMuted,
            formatter: (v: number) => formatDate(new Date(v).toISOString().slice(0, 10)),
          },
          splitLine: { show: false },
        },
        yAxis: {
          id: 'y:price',
          type: 'value',
          scale: true,
          axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v) },
          splitLine: { lineStyle: { color: theme.grid } },
        },
        // Drill-down: an episode asked for (from the matrix or the list) zooms the chart to its window; the chart's
        // own data transition animates it. Without one the whole period shows. Both ends are always stated.
        dataZoom: [
          // weakFilter: the price axis fits the visible days (a zoomed episode keeps its scale) and line segments
          // that cross the window edge stay drawn.
          { id: 'zoom-inside', type: 'inside', filterMode: 'weakFilter', ...zoom },
          { id: 'zoom-slider', type: 'slider', height: 18, bottom: 12, borderColor: theme.grid, filterMode: 'weakFilter', ...zoom },
        ],
        series: [
          {
            id: 'price',
            type: 'line',
            name: seriesName,
            data,
            connectNulls: false,
            showSymbol: data.length <= 60,
            symbolSize: 4,
            lineStyle: { color: theme.roles.primary, width: 1.5 },
            itemStyle: { color: theme.roles.primary },
            markArea: {
              silent: true,
              data: series.episodes.map((ep) => [
                {
                  name: ep === selected ? 'Tanlangan epizod' : '',
                  xAxis: ep.before_date,
                  itemStyle: { color: theme.warning, opacity: ep.episode_key === selected?.episode_key ? 0.28 : 0.1 },
                  label: { color: theme.textMuted, fontSize: 12 },
                },
                { xAxis: ep.end_date },
              ]),
            },
            markLine: selected
              ? {
                  silent: true,
                  symbol: 'none',
                  lineStyle: { color: theme.textMuted, type: 'dashed' },
                  label: { color: theme.textMuted, fontSize: 12, formatter: 'oldingi narx' },
                  data: [
                    [
                      { coord: [selected.before_date, Number(selected.before_price)] },
                      { coord: [selected.end_date, Number(selected.before_price)] },
                    ],
                  ],
                }
              : // Stated empty: merge mode would keep the previous episode's line after the selection is cleared.
                { data: [] },
          },
        ],
      })}
    />
  )
}

function RuleBlock({ rules, episode }: { rules: readonly MonitoringRule[]; episode: Episode }) {
  const matched = rulesForEpisode(rules, episode)
  if (!matched.length) {
    return (
      <p className={styles.muted}>
        Qoida versiyasi: <code>{episode.rule_version}</code> (qoida tavsifi ro‘yxatda topilmadi).
      </p>
    )
  }
  return (
    <ul className={styles.rules}>
      {matched.map((rule) => (
        <li key={`${rule.rule_id}@${rule.version}`}>
          <p className={styles.ruleTitle}>
            {rule.description_uz} <code>{rule.rule_id}@{rule.version}</code>
          </p>
          <p className={styles.params}>
            {Object.entries(rule.params).map(([k, v]) => (
              <span key={k}>
                <code>{k}</code> = {String(v)}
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
  sourceUrl,
  freshness,
}: {
  series: EnterpriseSeries
  episode: Episode
  rules: readonly MonitoringRule[]
  unit: string
  sourceUrl: string | null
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
        R = 100 × (P<sub>oxirgi</sub> / P<sub>oldingi</sub> − 1) = 100 × ({formatDecimalString(episode.end_price, 0)} /{' '}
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
                    <td>{(p.flags ?? []).join(', ') || '–'}</td>
                    <td>
                      {(p.observation_ids ?? []).map((id) => (
                        <code key={id} className={styles.id}>
                          {id}
                        </code>
                      ))}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>
      <EpisodeLineage episode={episode} observationIds={evidence.flatMap((p) => p.observation_ids ?? [])} sourceUrl={sourceUrl} />
    </div>
  )
}

/** The episode's rows traced to their stored file, line and raw row (GET /sources/lineage), with the formula. */
function EpisodeLineage({ episode, observationIds, sourceUrl }: { episode: Episode; observationIds: string[]; sourceUrl: string | null }) {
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
  const priceTypeLabel = datasetMeta?.price_types.find((p) => p.price_type === series?.price_type)?.label_uz ?? series?.price_type ?? ''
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

  return (
    <div className={styles.page}>
      {crumbs}
      <PageHeader
        title={series.entity_label}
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

      <Section title="Narx qatori" description="Bo‘yalgan oraliqlar: o‘sish epizodlari (oldingi kundan oxirigacha). Uzilishlar: kuzatuvsiz savdo kunlari, to‘ldirilmaydi.">
        <div className={styles.panel}>
          {series.points.length ? (
            <SeriesChart series={series} seriesName={priceTypeLabel} selected={selected} focus={Boolean(params.get('episode') || params.get('date'))} />
          ) : (
            <p className={styles.muted}>Bu qatorda kuzatuv yo‘q.</p>
          )}
        </div>
      </Section>

      <Section title={`Epizodlar (${series.episodes.length})`}>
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
      </Section>

      {selected && (
        <Section
          title={`Epizod tahlili: ${formatDate(selected.start_date)} – ${formatDate(selected.end_date)}`}
          actions={
            <span className={styles.sectionActions}>
              {/* The same days for every seller of this product and price type, side by side (the episode jump). */}
              <Link variant="standalone" href={jumpHref(selected, params.get('eval') === '1')}>
                Shu kunlarda barcha sotuvchilar
              </Link>
              <Link variant="standalone" href={explanationHref(selected)}>
                Narx izohi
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
          }
        >
          <EpisodeAnalysis
            series={series}
            episode={selected}
            rules={rulesQ.data ?? []}
            unit={unit}
            sourceUrl={datasetMeta?.source_url ?? null}
            freshness={freshness}
          />
          {rulesQ.isError && <p className={styles.muted}>Qoidalar ro‘yxati yuklanmadi: {problemMessage(rulesQ.error)}</p>}
        </Section>
      )}

      {series.signals.length > 0 && (
        <Section title={`Qatorning barcha signallari (${series.signals.length})`}>
          <div className={styles.signals}>
            {series.signals.map((s) => (
              <SignalCard
                key={s.signal_key}
                signal={s}
                headingLevel={3}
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
        </Section>
      )}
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
