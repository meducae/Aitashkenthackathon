/**
 * Market DNA workspace for one unit (/korxonalar/:entityId?dataset&product&price_type&at): the unit rail, the unit's
 * price series with its decisions (GET /market-dna/decision-history, directive 06 frame 4), the evidence of the chosen
 * period or decision (GET /sources/lineage), documented events, parallel moves as checkable questions, and the stored
 * DNA profile. The data class is checked before any request and again on the answer.
 */
import { modelLabel } from '../hypotheses/model'
import { type ReactNode, useEffect, useMemo } from 'react'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { ApiProblem, problemMessage } from '../../api/client'
import {
  Badge,
  Button,
  DemoBadge,
  EmptyState,
  ErrorState,
  Link,
  Notice,
  PageHeader,
  Select,
  Skeleton,
} from '../../design-system/components'
import { Inspector, Kpi, KpiStrip, PageGrid, Panel, Region, WithInspector } from '../../design-system/layout'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'
import { HypothesisEntry } from '../hypotheses/entry'
import { ObservedExpectedBlock } from '../hypotheses/blocks'
import { AsOf } from '../shared/AsOf'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { OBSERVED_FAMILY } from '../shared/dataClass'
import { EvidencePanel } from '../shared/EvidencePanel'
import { useLineages } from '../shared/sourcesApi'
import {
  type DecisionHistoryOut,
  type DecisionRow,
  type DnaProfileOut,
  type HistoryPeriod,
  type HistoryQuery,
  type PriceDecision,
  useDecisionHistory,
  useEntityProfiles,
  useObservationDatasets,
  useUnits,
} from './api'
import { explainHref } from './explanation'
import {
  classAllowed,
  COMPONENT_LABEL,
  EVENT_KIND_LABEL,
  PARAMETER_STATUS_LABEL,
  decisionEvidence,
  groupParameters,
  offeredPriceTypes,
  periodEvidence,
  profileFor,
  resolveMode,
  scopeHref,
  chartDecisions,
  markerNote,
  openingType,
  seriesPoints,
  seriesSource,
  tableRecords,
} from './model'
import { DecisionBars } from './DecisionBars'
import { ParameterIntervals } from './ParameterIntervals'
import { UnitRail } from './UnitRail'
import styles from './DnaPage.module.css'
import { OpenAnalystLink } from '../analyst/OpenAnalyst'

const price = (v: number) => formatNumber(v, Number.isInteger(v) ? 0 : 2)
const pct = (v: number) => formatPercent(v, 2)

function share(value: number | null | undefined, ci: { ci_low?: number | null; ci_high?: number | null } | null | undefined) {
  if (value == null) return { text: null, note: 'kamida 10 ta interval kerak' }
  const interval =
    ci?.ci_low != null && ci.ci_high != null
      ? `95 %: ${formatPercent(ci.ci_low * 100, 1, false)} – ${formatPercent(ci.ci_high * 100, 1, false)}`
      : undefined
  return { text: formatPercent(value * 100, 1, false), note: interval }
}

function rowsText(rows: readonly DecisionRow[]) {
  return rows.map((r) => `${formatDate(r.obs_date)}: ${r.price}`).join(' · ')
}

function KeyFigures({ h }: { h: DecisionHistoryOut }) {
  const up = share(h.up_frequency, h.up_frequency_ci)
  const down = share(h.down_frequency, h.down_frequency_ci)
  return (
    <KpiStrip label="Qisqacha">
      <Kpi
        label="Kuzatilgan davr"
        value={`${formatDate(h.first_date)} – ${formatDate(h.last_date)}`}
        meta={`${formatNumber(h.observations)} ta kuzatuv`}
      />
      <Kpi
        label="Narx o‘zgarishlari"
        value={formatNumber(h.changes)}
        meta={
          <>
            <span className={styles.up}>▲ {formatNumber(h.ups)}</span> · <span className={styles.down}>▼ {formatNumber(h.downs)}</span>
          </>
        }
      />
      <Kpi
        label="Oshish chastotasi"
        value={up.text ? <span className={styles.up}>{up.text}</span> : null}
        meta={up.note}
        status={up.text ? 'ready' : 'unavailable'}
        unavailableText="—"
      />
      <Kpi
        label="Pasayish chastotasi"
        value={down.text ? <span className={styles.down}>{down.text}</span> : null}
        meta={down.note}
        status={down.text ? 'ready' : 'unavailable'}
        unavailableText="—"
      />
      <Kpi
        label="Odatiy qadam"
        value={h.typical_step_pct == null ? null : formatPercent(h.typical_step_pct, 2, false)}
        meta={h.typical_step_abs == null ? 'kamida 3 ta o‘zgarish kerak' : `${price(h.typical_step_abs)} ${h.unit_label ?? ''}`}
        status={h.typical_step_pct == null ? 'unavailable' : 'ready'}
        unavailableText="—"
      />
    </KpiStrip>
  )
}

/** The unit's observed series with its decisions marked; a point opens its rows in the inspector. */
function SeriesChart({ h, at, onSelect }: { h: DecisionHistoryOut; at: string | null; onSelect: (date: string) => void }) {
  const periods = useMemo(() => h.periods ?? [], [h.periods])
  const observed = useMemo(() => seriesPoints(periods), [periods])
  const markers = useMemo(
    () => chartDecisions(h.decisions).map((d) => ({ date: d.obs_date, label: `${d.direction === 'up' ? '▲' : '▼'} ${pct(d.change_pct)}` })),
    [h.decisions],
  )
  const selectedRef = periods.find((p) => p.period === at)?.observation_ids[0] ?? null
  return (
    <ObservedExpectedBlock
      dataClass={h.context.provenance}
      unit={h.unit_label ?? 'narx'}
      observed={observed}
      markers={markers}
      disclosure={{
        source: seriesSource(h.context.provenance, h.context.demo, h.context.dataset_label),
        freq: h.freq,
        period: h.first_date && h.last_date ? { start: h.first_date, end: h.last_date } : null,
      }}
      selectedRef={selectedRef}
      onSelectPoint={(ref) => {
        const period = periods.find((p) => p.observation_ids.includes(ref))
        if (period) onSelect(period.period)
      }}
    />
  )
}

function DecisionLineage({ decision, datasetId, modelVersion }: { decision: PriceDecision; datasetId: string; modelVersion: string }) {
  const lineagesQ = useLineages(
    datasetId,
    decision.rows.map((r) => r.observation_id),
  )
  const failed = lineagesQ.find((q) => q.isError)
  const isPending = lineagesQ.some((q) => q.isPending)
  const lineages = lineagesQ.flatMap((q) => (q.data ? [q.data] : []))
  const evidence = !isPending && !failed ? decisionEvidence(decision, lineages, modelVersion, { price, percent: pct }) : undefined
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

function PeriodLineage({ period, datasetId, modelVersion }: { period: HistoryPeriod; datasetId: string; modelVersion: string }) {
  const lineagesQ = useLineages(datasetId, period.observation_ids)
  const failed = lineagesQ.find((q) => q.isError)
  const isPending = lineagesQ.some((q) => q.isPending)
  const lineages = lineagesQ.flatMap((q) => (q.data ? [q.data] : []))
  const evidence = !isPending && !failed ? periodEvidence(period, lineages, modelVersion, { price }) : undefined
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

function Decisions({
  h,
  at,
  onSelect,
  synthetic,
}: {
  h: DecisionHistoryOut
  at: string | null
  onSelect: (date: string) => void
  synthetic: boolean
}) {
  const newestFirst = [...h.decisions].reverse()
  return (
    <>
      <div className={styles.tableScroll}>
        <table className={styles.table}>
          <caption className={styles.srOnly}>Narx qarorlari (eng yangisi birinchi)</caption>
          <thead>
            <tr>
              <th scope="col">Sana</th>
              <th scope="col" className={styles.num}>
                Oldingi narx → narx
              </th>
              <th scope="col" className={styles.num}>
                O‘zgarish
              </th>
              <th scope="col" className={styles.num}>
                Ketma-ket oshish
              </th>
              <th scope="col" className={styles.num}>
                USD/UZS shu kuni
              </th>
              <th scope="col">
                <span className={styles.srOnly}>Dalil</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {newestFirst.map((d) => {
              const isSelected = d.obs_date === at
              return (
                <tr key={d.obs_date} data-selected={isSelected || undefined}>
                  <th scope="row">
                    {formatDate(d.obs_date)} <span className={styles.muted}>(oldingi: {formatDate(d.previous_date)})</span>
                  </th>
                  <td className={styles.num}>
                    {price(d.previous_price)} → {price(d.price)}
                  </td>
                  <td className={`${styles.num} ${d.direction === 'up' ? styles.up : styles.down}`}>
                    {d.direction === 'up' ? '▲' : '▼'} {pct(d.change_pct)}
                  </td>
                  <td className={styles.num}>
                    {d.consecutive_rises > 0 ? `${d.consecutive_rises} (${formatDate(d.rise_started)} dan)` : '—'}
                  </td>
                  <td className={styles.num}>
                    {d.usd_uzs?.change_pct != null ? pct(d.usd_uzs.change_pct) : <span className={styles.muted}>kuzatuv yo‘q</span>}
                  </td>
                  <td>
                    <span className={styles.actions}>
                      {/* Stays mounted when chosen, so keyboard focus is kept; aria-pressed says it is open. */}
                      <Button
                        size="sm"
                        variant="tertiary"
                        aria-label={`Dalil: ${formatDate(d.obs_date)}`}
                        aria-pressed={isSelected}
                        onPress={() => onSelect(d.obs_date)}
                      >
                        Dalil
                      </Button>
                      {/* The decision's own period as the event: the base is the previous observed period. */}
                      <Link
                        href={explainHref({
                          dataset_id: h.context.dataset_id,
                          product_key: h.product_key,
                          entity_id: h.entity_id,
                          price_type: h.price_type,
                          start: d.obs_date,
                          end: d.obs_date,
                          synthetic,
                        })}
                        aria-label={`Izohlash: ${formatDate(d.obs_date)}`}
                      >
                        Izohlash
                      </Link>
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className={styles.muted}>Qaror — ikki qo‘shni davr orasidagi o‘zgarish; USD/UZS — kontekst, sabab emas.</p>
    </>
  )
}

function Events({ h }: { h: DecisionHistoryOut }) {
  return (
    <ul className={styles.list}>
      {h.events.map((e) => (
        <li key={`${e.obs_date}:${e.kind}:${e.note_uz}`} className={styles.card}>
          <p className={styles.cardTitle}>
            {formatDate(e.obs_date)} · {EVENT_KIND_LABEL[e.kind] ?? e.kind}
          </p>
          <p className={styles.question}>{e.note_uz}</p>
          <p className={styles.muted}>Manba: {e.source}</p>
          <p className={styles.rows}>Asl qatorlar: {rowsText(e.rows)}</p>
        </li>
      ))}
    </ul>
  )
}

function ParallelMoves({ h }: { h: DecisionHistoryOut }) {
  return (
    <ul className={styles.list}>
      {h.parallel_moves.map((m) => (
        <li key={m.obs_date} className={styles.card}>
          <p className={styles.cardTitle}>
            {formatDate(m.obs_date)} · {m.direction === 'up' ? 'oshish' : 'pasayish'} {pct(m.change_pct)} ·{' '}
            {formatNumber(m.independent_peers)} ta mustaqil birlik shu yo‘nalishda
          </p>
          <p className={styles.question}>{m.question_uz}</p>
          <p className={styles.muted}>
            Tasodifan kutilgan: {formatNumber(m.expected_same_way, 2)} ta · p = {m.p_value.toPrecision(3)} (Bonferroni)
          </p>
          <div className={styles.tableScroll}>
            <table className={styles.table}>
              <caption className={styles.srOnly}>Shu kuni harakat qilgan birliklar</caption>
              <thead>
                <tr>
                  <th scope="col">Birlik</th>
                  <th scope="col" className={styles.num}>
                    O‘zgarish
                  </th>
                  <th scope="col">Asl qatorlar</th>
                </tr>
              </thead>
              <tbody>
                {m.peers.map((p) => (
                  <tr key={p.entity_id}>
                    <th scope="row">
                      {p.entity_label}{' '}
                      {p.same_owner && (
                        <Badge size="sm" tone="info">
                          shu egasi · sanalmagan
                        </Badge>
                      )}
                    </th>
                    <td className={styles.num}>{pct(p.change_pct)}</td>
                    <td className={styles.wrap}>{rowsText(p.rows)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {m.peers_total > m.peers.length && (
            <p className={styles.muted}>Yana {formatNumber(m.peers_total - m.peers.length)} ta birlik ro‘yxatga sig‘madi.</p>
          )}
        </li>
      ))}
    </ul>
  )
}

/** The stored profile; its as-of carries the history's stale flag, and an older window is said, never hidden. */
function Profile({
  profile,
  h,
  labelOf,
}: {
  profile: DnaProfileOut | undefined
  h: DecisionHistoryOut
  labelOf: (datasetId: string) => string | undefined // a source's own label; ids are never shown
}) {
  if (!profile) return <p className={styles.muted}>Bu qator uchun DNK profili hali hisoblanmagan.</p>
  return (
    <>
      <p className={styles.meta}>
        <span>
          Oyna: {formatDate(profile.window_start)} – {formatDate(profile.window_end)}
        </span>
        {profile.parameters[0]?.coverage != null && (
          // One series behind every parameter: its coverage is theirs.
          <span>Qamrov: {formatPercent(profile.parameters[0].coverage * 100, 1, false)}</span>
        )}
        <AsOf date={profile.window_end} stale={h.stale} />
        <span title={profile.parameters[0]?.model_version ?? undefined}>
          {profile.parameters[0]?.model_version ? modelLabel(profile.parameters[0].model_version) : 'Model: —'}
        </span>
        {h.as_of && profile.window_end < h.as_of && (
          <span className={styles.muted}>qarorlar tarixi {formatDate(h.as_of)} gacha</span>
        )}
      </p>
      <div className={styles.intervals}>
        <ParameterIntervals parameters={profile.parameters} unit="elastiklik" title="Ta’sirchanlik (elastiklik)" zeroLine />
        <ParameterIntervals parameters={profile.parameters} unit="%" title="Narx xulqi (%)" />
      </div>
      <div className={styles.tableScroll}>
        <table className={styles.table}>
          <caption className={styles.srOnly}>DNK parametrlari</caption>
          <thead>
            <tr>
              <th scope="col">Parametr</th>
              <th scope="col" className={styles.num}>
                Qiymat
              </th>
              <th scope="col">95 % oraliq</th>
              <th scope="col">Holat</th>
              <th scope="col" className={styles.num}>
                Kuzatuvlar
              </th>
              <th scope="col">Izoh</th>
            </tr>
          </thead>
          {groupParameters(profile.parameters).map((g) => (
            <tbody key={g.status}>
              <tr>
                <th scope="colgroup" colSpan={6} className={styles.group}>
                  {g.title}
                </th>
              </tr>
              {g.rows.map((p) => (
              <tr key={p.parameter_id}>
                <th scope="row">
                  {p.label_uz} <span className={styles.muted}>· {COMPONENT_LABEL[p.component]}</span>
                  {p.method && p.method !== '—' && (
                    <div className={styles.muted}>
                      {p.method}
                      {p.source_dataset !== h.context.dataset_id && labelOf(p.source_dataset)
                        ? ` · manba: ${labelOf(p.source_dataset)}`
                        : ''}
                    </div>
                  )}
                </th>
                <td className={styles.num}>
                  {p.value == null ? '—' : `${formatNumber(p.value, 3)}${p.unit ? ` ${p.unit}` : ''}`}
                </td>
                <td>
                  {p.uncertainty?.ci_low != null && p.uncertainty.ci_high != null
                    ? `${formatNumber(p.uncertainty.ci_low, 3)} – ${formatNumber(p.uncertainty.ci_high, 3)}`
                    : '—'}
                </td>
                <td>{PARAMETER_STATUS_LABEL[p.status]}</td>
                <td className={styles.num}>
                  {formatNumber(p.n_obs)}
                  {p.min_n != null && (
                    <div className={styles.muted}>
                      kamida {formatNumber(p.min_n)} ta {p.min_n_basis ?? ''}
                    </div>
                  )}
                </td>
                <td className={styles.wrap}>{p.note_uz ?? ''}</td>
              </tr>
              ))}
            </tbody>
          ))}
        </table>
      </div>
    </>
  )
}

export default function EntityPage() {
  const { entityId } = useParams()
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const datasetId = params.get('dataset')
  const productKey = params.get('product')
  const priceType = params.get('price_type')
  const at = params.get('at')
  const datasetsQ = useObservationDatasets()
  const mode = resolveMode(datasetsQ.data ?? [], params.get('eval') === '1')
  const ds = datasetsQ.data?.find((d) => d.dataset_id === datasetId)
  // The dataset's class is checked against the mode before any request, and a dataset the list does not name is never
  // fetched; the class of every answer is checked again below.
  const demoData = ds?.demo === true // generated demo data: simulation and evaluation only, never requested here
  const blockedClass = ds && (demoData || !classAllowed(ds.data_class, mode.synthetic)) ? ds.data_class : null
  const listed = datasetsQ.isSuccess && ds !== undefined
  const allowed = listed && blockedClass === null
  // The rail lists the units of the dataset and product in view (the mode's first when the link names another).
  const railDataset = mode.datasets.find((d) => d.dataset_id === datasetId) ?? mode.datasets[0]
  const railProduct =
    railDataset?.product_keys.find((k) => k.product_key === productKey) ?? railDataset?.product_keys[0]
  // The rail lists the mode's own datasets only, so it is shown (and fetched) whatever the link names.
  const unitsQ = useUnits(railDataset?.dataset_id ?? null, railProduct?.product_key ?? null)
  // The history is asked for a type the unit has, from the units list, so it never answers price_type_required and the
  // page opens with data (openingType). A unit the list does not name is asked without a type, and the 422's types
  // decide the same way. Types are never mixed: the header names the type and switches to the unit's others.
  const unitsForUnit = railDataset?.dataset_id === datasetId && railProduct?.product_key === productKey
  const unitRow = unitsForUnit ? tableRecords(unitsQ.data, 'units').find((u) => String(u.entity_id) === entityId) : undefined
  const unitTypes = String(unitRow?.price_types ?? '')
    .split(', ')
    .filter(Boolean)
  // One display name: the list's, in every state (the history's own label once it loads is the same name).
  const unitName = (unitRow?.entity_label ? String(unitRow.entity_label) : null) ?? entityId
  const ownType = openingType(unitTypes, ds?.price_types ?? [])
  const waitingForTypes = !priceType && unitsForUnit && unitsQ.isPending
  const query: HistoryQuery | null =
    entityId && datasetId && productKey && allowed && !waitingForTypes
      ? { dataset_id: datasetId, entity_id: entityId, product_key: productKey, price_type: priceType ?? ownType }
      : null
  const historyQ = useDecisionHistory(query)
  const profilesQ = useEntityProfiles(entityId, datasetId, allowed)
  const h = historyQ.data

  useEffect(() => {
    document.title = h ? `${h.entity_label} · Market DNA` : 'Market DNA'
  }, [h])

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    next.set(key, value)
    setParams(next, { replace: true, state: location.state })
  }

  // The type a unit with several opens is stated in the link (an explicit, labelled choice the header can switch).
  const offered = offeredPriceTypes(historyQ.error)
  const autoType = priceType ? null : openingType(offered, ds?.price_types ?? [])
  const linkType = priceType ? null : unitTypes.length > 1 ? ownType : autoType
  useEffect(() => {
    if (linkType) set('price_type', linkType)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- set changes every render; linkType decides
  }, [linkType])
  const typeLabel = (t: string) => ds?.price_types.find((p) => p.price_type === t)?.label_uz ?? t

  const rail =
    railDataset && railProduct ? (
      <UnitRail
        mode={mode}
        dataset={railDataset}
        product={railProduct}
        unitsQ={unitsQ}
        selected={entityId ?? null}
        district={params.get('district')}
        onScope={(s) => navigate(scopeHref(s))}
      />
    ) : null
  const frame = (detail: ReactNode) => (
    <div className={styles.page}>
      <PageGrid>
        {rail && <Region span={3}>{rail}</Region>}
        <Region span={rail ? 9 : 12}>
          <div className={styles.detail}>{detail}</div>
        </Region>
      </PageGrid>
    </div>
  )

  if (!entityId || !datasetId || !productKey) {
    return frame(
      <EmptyState
        headingLevel={1}
        icon="layer"
        title="Korxona topilmadi"
        description="Havolada maʼlumotlar to‘plami yoki tovar ko‘rsatilmagan: korxonani ro‘yxatdan tanlang."
        action={<Link href="/korxonalar">Birliklar ro‘yxati</Link>}
      />,
    )
  }
  const heading = (
    <PageHeader
      title={unitName}
      meta={ds ? <span className={styles.meta}><DataClassBadge value={ds.data_class} /></span> : undefined}
    />
  )
  if (datasetsQ.isError) {
    return frame(
      <>
        {heading}
        <ErrorState
          title="Maʼlumotlar to‘plamlari yuklanmadi"
          description={problemMessage(datasetsQ.error)}
          onRetry={() => datasetsQ.refetch()}
          isRetrying={datasetsQ.isFetching}
        />
      </>,
    )
  }
  if (datasetsQ.isSuccess && !ds) {
    return frame(
      <>
        {heading}
        <Notice tone="warning" title="Maʼlumotlar to‘plami topilmadi">
          «{datasetId}» joriy snapshotda yo‘q. <Link href={scopeHref({ dataset: null, product: null, eval: mode.synthetic })}>Birliklar ro‘yxati</Link>
        </Notice>
      </>,
    )
  }
  if (demoData) {
    return frame(
      <>
        {heading}
        <Notice tone="warning" title="Bu bo‘limda ko‘rsatilmaydi">
          Sintetik demo maʼlumotlar faqat simulyatsiya va baholashda ishlatiladi.
        </Notice>
      </>,
    )
  }
  const refused = blockedClass ?? (h && !classAllowed(h.context.provenance, mode.synthetic) ? h.context.provenance : null)
  if (refused) {
    // A way into the mode that shows this class, never a mixed screen: the sample in evaluation mode, observed rows
    // outside it; simulation outputs and estimates have their own areas.
    const reopen = (synthetic: boolean) => {
      const next = new URLSearchParams(params)
      if (synthetic) next.set('eval', '1')
      else next.delete('eval')
      return `${location.pathname}?${next.toString()}`
    }
    return frame(
      <>
        {heading}
        {refused === 'synthetic_evaluation' ? (
          <Notice tone="warning" title="Sintetik baholash maʼlumoti">
            Bu qator faqat sintetik baholash rejimida ko‘rsatiladi. <Link href={reopen(true)}>Baholash rejimida ochish</Link>
          </Notice>
        ) : OBSERVED_FAMILY.has(refused as never) && !mode.demo ? (
          <Notice tone="warning" title="Kuzatilgan maʼlumot">
            Baholash rejimida faqat sintetik namuna ko‘rsatiladi. <Link href={reopen(false)}>Kuzatilgan narxlar bilan ochish</Link>
          </Notice>
        ) : (
          <Notice tone="warning" title="Bu bo‘limda ko‘rsatilmaydi">
            Simulyatsiya natijalari va baholangan parametrlar o‘z bo‘limlarida.
          </Notice>
        )}
      </>,
    )
  }
  if (datasetsQ.isPending || historyQ.isPending) {
    return frame(
      <>
        {heading}
        <div role="status" aria-label="Narx qarorlari tarixi yuklanmoqda" className={styles.detail}>
          <Skeleton shape="block" height="4rem" />
          <Skeleton shape="block" height="16rem" />
        </div>
      </>,
    )
  }
  if (autoType) {
    return frame(
      <>
        {heading}
        <Skeleton shape="block" height="16rem" />
      </>,
    )
  }
  if (historyQ.error instanceof ApiProblem && historyQ.error.code === 'unknown_entity') {
    return frame(
      <>
        {heading}
        <EmptyState
          icon="layer"
          title="Korxona topilmadi"
          description={problemMessage(historyQ.error)}
          action={
            <Link href={scopeHref({ dataset: datasetId, product: productKey, eval: mode.synthetic })}>Birliklar ro‘yxati</Link>
          }
        />
      </>,
    )
  }
  if (historyQ.error instanceof ApiProblem && historyQ.error.code === 'unknown_product_key') {
    // An old link (a bookmark, a shared URL) can carry a product key from an earlier snapshot: the source re-keyed its
    // products (uzex.uz moved to contract-level keys), so this unit has no rows under that key now. Not a load error.
    return frame(
      <>
        {heading}
        <EmptyState
          icon="layer"
          title="Tovar joriy snapshotda yo‘q"
          description="Havola eski snapshotdagi tovar kalitiga olib keladi: bu korxonaning shu tovar bo‘yicha qatorlari joriy maʼlumotlarda yo‘q. Tovarni birliklar ro‘yxatidan qayta tanlang."
          action={<Link href={scopeHref({ dataset: datasetId, product: null, eval: mode.synthetic })}>Birliklar ro‘yxati</Link>}
        />
      </>,
    )
  }
  if (historyQ.isError || !h) {
    return frame(
      <>
        {heading}
        <ErrorState
          title="Narx qarorlari tarixi yuklanmadi"
          description={problemMessage(historyQ.error)}
          onRetry={() => historyQ.refetch()}
          isRetrying={historyQ.isFetching}
        />
      </>,
    )
  }

  const posted = h.series_kind === 'posted'
  const productLabel = ds?.product_keys.find((k) => k.product_key === productKey)
  const productName = productLabel?.label ?? h.product_key // Uzbek Latin; spec_label is the source's own text
  const caseParam = params.get('case')
  // Decision 16: an entry into the hypotheses workspace. A view opened from a case links back to it; otherwise a case
  // is opened only after the entry's confirmation, fixed to this history's data class and observed period.
  const hypotheses = caseParam ? (
    <HypothesisEntry caseId={caseParam} />
  ) : h.observations > 0 ? (
    <HypothesisEntry
      scope={{
        title: `${h.entity_label} · ${productName}: narx DNK`,
        summary: `${h.entity_label} narx xulq-atvori (${formatDate(h.first_date)} – ${formatDate(h.last_date)}) bo‘yicha gipotezalarni tekshirish.`,
        dataset_id: h.context.dataset_id,
        product_key: h.product_key,
        period_start: h.first_date,
        period_end: h.last_date,
        data_class: h.context.provenance,
      }}
    />
  ) : undefined
  // A date that is both a decision and a period opens the decision: its evidence holds that period's rows and the
  // previous period's, with the change formula.
  const decision = h.decisions.find((d) => d.obs_date === at)
  const period = decision ? undefined : (h.periods ?? []).find((p) => p.period === at)
  const inspector =
    decision || period ? (
      <Inspector title={`${formatDate(at)} · ${decision ? 'narx qarori' : 'kuzatuv'}`}>
        {decision ? (
          <DecisionLineage decision={decision} datasetId={h.context.dataset_id} modelVersion={h.model_version} />
        ) : (
          period && <PeriodLineage period={period} datasetId={h.context.dataset_id} modelVersion={h.model_version} />
        )}
      </Inspector>
    ) : undefined

  return frame(
    <>
      <PageHeader
        title={h.entity_label}
        actions={
          <>
            {hypotheses}
            <OpenAnalystLink
              context={{ kind: 'dna_profile', entity: entityId ?? null, dataset_id: h.context.dataset_id, product_key: productKey, price_type: h.price_type ?? null }}
            />
          </>
        }
        eyebrow={`${productName}${h.price_type ? ` · ${typeLabel(h.price_type)}` : ''}${h.unit_label ? ` · ${h.unit_label}` : ''}`}
        meta={
          <span className={styles.meta}>
            <DataClassBadge value={h.context.provenance} />
            {h.context.demo && <DemoBadge />}
            <Badge size="sm" tone="neutral" className={styles.wrapBadge}>
              {h.origin_label_uz}
            </Badge>
            <Badge size="sm" tone={posted ? 'neutral' : 'warning'} className={styles.wrapBadge}>
              {h.series_kind_label_uz}
            </Badge>
            {h.owner_id && <Badge size="sm">Egasi: {h.owner_id} · tasdiqlangan</Badge>}
            <AsOf date={h.as_of} stale={h.stale} />
            <SourceLink url={ds?.source_url} />
          </span>
        }
      />
      {unitTypes.length > 1 && h.price_type && (
        <div className={styles.filters}>
          <Select
            label="Narx turi"
            options={unitTypes.map((t) => ({ id: t, label: typeLabel(t) }))}
            selectedKey={h.price_type}
            onSelectionChange={(key) => set('price_type', String(key))}
          />
        </div>
      )}
      <NonObservedNotice value={h.context.provenance} datasetLabel={h.context.dataset_label ?? undefined} />
      {h.stale && h.stale_reason_uz && (
        <Notice tone="warning" title="Maʼlumot eskirgan">
          {h.stale_reason_uz}
        </Notice>
      )}
      {h.observations === 0 ? (
        <EmptyState
          icon="history"
          title="Bu do‘kon uchun kuzatuv yuklanmagan"
          description="Do‘kon narx tarixi faqat uning o‘z e’lon qilingan narxlaridan tuziladi."
          action={
            // The sources page lists every source, its freshness and its loads. No screen in the final stores a store's
            // own prices into its history, so the action promises no upload.
            <Link href="/manbalar">Ma’lumot va metodologiya</Link>
          }
        />
      ) : (
        <>
          <KeyFigures h={h} />
          <WithInspector inspector={inspector}>
            <Panel level="primary" title="Narx qatori" meta={`${formatNumber((h.periods ?? []).length)} ta davr · ${formatNumber(h.decisions.length)} ta qaror${markerNote(h.decisions.length)}`}>
              <SeriesChart h={h} at={at} onSelect={(date) => set('at', date)} />
            </Panel>
          </WithInspector>
          <Panel level="secondary" title={`Narx qarorlari (${formatNumber(h.decisions.length)})`}>
            {h.decisions.length === 0 ? (
              <p className={styles.muted}>Ikki qo‘shni davr orasida narx o‘zgarmagan.</p>
            ) : (
              <>
                <DecisionBars decisions={h.decisions} />
                <Decisions h={h} at={at} onSelect={(date) => set('at', date)} synthetic={mode.synthetic} />
              </>
            )}
          </Panel>
          {h.events.length > 0 && (
            <Panel level="secondary" title={`Hujjatlangan hodisalar (${formatNumber(h.events.length)})`}>
              <Events h={h} />
            </Panel>
          )}
          <Panel level="secondary" title="Bir vaqtli harakatlar" meta="tekshiriladigan savol, xulosa emas">
            {h.parallel_moves.length === 0 ? (
              <p className={styles.muted}>Tasodifdan ortiq bir vaqtli harakat topilmadi.</p>
            ) : (
              <ParallelMoves h={h} />
            )}
          </Panel>
        </>
      )}
      <Panel level="secondary" title="DNK profili">
        {profilesQ.isPending ? (
          <Skeleton shape="block" height="6rem" />
        ) : profilesQ.isError ? (
          <p className={styles.muted}>Profil yuklanmadi: {problemMessage(profilesQ.error)}</p>
        ) : (
          <Profile
            profile={profileFor(profilesQ.data, h.product_key, h.price_type)}
            h={h}
            labelOf={(id) => datasetsQ.data?.find((d) => d.dataset_id === id)?.label}
          />
        )}
      </Panel>
      {h.limitations.length > 0 && (
        <Panel level="utility" title="Cheklovlar" headingLevel={3}>
          <ul className={styles.rows}>
            {h.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </Panel>
      )}
    </>,
  )
}
