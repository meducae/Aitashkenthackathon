/**
 * Market DNA of one unit (/korxonalar/:entityId?dataset&product&price_type): its history of price decisions on the
 * current snapshot (GET /market-dna/decision-history, directive 06 frame 4) and its latest DNA profile. Every decision
 * opens its original rows (GET /sources/lineage); parallel moves are checkable questions with the peers' rows, never
 * findings; the origin and the series kind are labelled on the page (a published bound is never the store's pricing).
 */
import { useEffect } from 'react'
import { useLocation, useParams, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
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
  Select,
  Skeleton,
} from '../../design-system/components'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'
import { AsOf } from '../shared/AsOf'
import { DataClassBadge, NonObservedNotice } from '../shared/DataClassBadge'
import { HypothesisEntry } from '../hypotheses/entry'
import { EvidencePanel } from '../shared/EvidencePanel'
import { explainHref } from './explanation'
import { useLineages } from '../shared/sourcesApi'
import {
  type DecisionHistoryOut,
  type DecisionRow,
  type DnaProfileOut,
  type HistoryQuery,
  type PriceDecision,
  useDecisionHistory,
  useEntityProfiles,
  useObservationDatasets,
} from './api'
import {
  classAllowed,
  COMPONENT_LABEL,
  EVENT_KIND_LABEL,
  PARAMETER_STATUS_LABEL,
  decisionEvidence,
  offeredPriceTypes,
  profileFor,
} from './model'
import styles from './DnaPage.module.css'

const price = (v: number) => formatNumber(v, Number.isInteger(v) ? 0 : 2)
const pct = (v: number) => formatPercent(v, 2)

function share(value: number | null | undefined, ci: { ci_low?: number | null; ci_high?: number | null } | null | undefined) {
  if (value == null) return { text: '—', note: 'kamida 10 ta yaroqli interval kerak' }
  const interval =
    ci?.ci_low != null && ci.ci_high != null
      ? `95 % oraliq: ${formatPercent(ci.ci_low * 100, 1, false)} – ${formatPercent(ci.ci_high * 100, 1, false)}`
      : undefined
  return { text: formatPercent(value * 100, 1, false), note: interval }
}

function rowsText(rows: readonly DecisionRow[]) {
  return rows.map((r) => `${formatDate(r.obs_date)}: ${r.price}`).join(' · ')
}

function KeyFigures({ h }: { h: DecisionHistoryOut }) {
  const up = share(h.up_frequency, h.up_frequency_ci)
  const down = share(h.down_frequency, h.down_frequency_ci)
  const figures: { label: string; value: string; note?: string }[] = [
    {
      label: 'Kuzatilgan davr',
      value: `${formatDate(h.first_date)} – ${formatDate(h.last_date)}`,
      note: `${formatNumber(h.observations)} ta kuzatuv · ${formatNumber(h.valid_intervals)} ta ketma-ket interval`,
    },
    {
      label: 'Narx o‘zgargan kunlar',
      value: formatNumber(h.changes),
      note: `${formatNumber(h.ups)} ta oshish · ${formatNumber(h.downs)} ta pasayish · ${formatNumber(h.unchanged)} ta o‘zgarishsiz`,
    },
    { label: 'Oshish chastotasi', value: up.text, note: up.note },
    { label: 'Pasayish chastotasi', value: down.text, note: down.note },
    {
      label: 'Odatiy qadam',
      value: h.typical_step_pct == null ? '—' : formatPercent(h.typical_step_pct, 2, false),
      note:
        h.typical_step_abs == null
          ? 'kamida 3 ta o‘zgarish kerak'
          : `${price(h.typical_step_abs)} ${h.unit_label ?? ''} (o‘zgarishlar medianasi)`,
    },
  ]
  return (
    <div className={styles.panel}>
      <AsOf date={h.as_of} stale={h.stale} />
      <dl className={styles.keyFigures}>
        {figures.map((f) => (
          <div key={f.label}>
            <dt className={styles.kLabel}>{f.label}</dt>
            <dd className={styles.kValue}>{f.value}</dd>
            {f.note && <dd className={styles.kNote}>{f.note}</dd>}
          </div>
        ))}
      </dl>
    </div>
  )
}

/** The selected decision's rows traced to their stored file, line and raw row, with the formula. */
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

function Decisions({
  h,
  selected,
  onSelect,
  synthetic,
}: {
  h: DecisionHistoryOut
  selected: string | null
  onSelect: (date: string) => void
  synthetic: boolean
}) {
  const newestFirst = [...h.decisions].reverse()
  const chosen = h.decisions.find((d) => d.obs_date === selected)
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
              const isSelected = d.obs_date === selected
              return (
                <tr key={d.obs_date} data-selected={isSelected || undefined}>
                  <th scope="row">
                    {formatDate(d.obs_date)} <span className={styles.muted}>(oldingi: {formatDate(d.previous_date)})</span>
                  </th>
                  <td className={styles.num}>
                    {price(d.previous_price)} → {price(d.price)}
                  </td>
                  <td className={styles.num}>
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
                      {isSelected ? (
                        <span className={styles.muted}>Tanlangan</span>
                      ) : (
                        <Button size="sm" variant="tertiary" aria-label={`Dalil: ${formatDate(d.obs_date)}`} onPress={() => onSelect(d.obs_date)}>
                          Dalil
                        </Button>
                      )}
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
      <p className={styles.muted}>
        Qaror — ikki qo‘shni davr orasidagi narx o‘zgarishi; uzilish orqali o‘zgarish hisoblanmaydi. USD/UZS — shu kungi
        kurs o‘zgarishi, sabab emas, kontekst.
      </p>
      {chosen && <DecisionLineage decision={chosen} datasetId={h.context.dataset_id} modelVersion={h.model_version} />}
    </>
  )
}

function Events({ h }: { h: DecisionHistoryOut }) {
  if (h.events.length === 0) return <p className={styles.muted}>Hujjatlangan hodisa yo‘q.</p>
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
  if (h.parallel_moves.length === 0) {
    return (
      <p className={styles.muted}>
        Tasodifdan ortiq bir vaqtli harakat topilmadi: har bir mustaqil birlikning o‘z o‘zgarish chastotasi bilan
        solishtirildi.
      </p>
    )
  }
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
            Tasodifan kutilgan: {formatNumber(m.expected_same_way, 2)} ta · p = {m.p_value.toPrecision(3)} (Bonferroni bilan
            tekshirildi)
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
            <p className={styles.muted}>
              Yana {formatNumber(m.peers_total - m.peers.length)} ta birlik ro‘yxatga sig‘madi.
            </p>
          )}
        </li>
      ))}
    </ul>
  )
}

/** The stored profile; its as-of carries the history's stale flag, and an older window is said, never hidden. */
function Profile({ profile, h }: { profile: DnaProfileOut | undefined; h: DecisionHistoryOut }) {
  if (!profile) {
    return <p className={styles.muted}>Bu qator uchun DNK profili hali hisoblanmagan.</p>
  }
  return (
    <>
      <p className={styles.meta}>
        <span>
          Oyna: {formatDate(profile.window_start)} – {formatDate(profile.window_end)}
        </span>
        <AsOf date={profile.window_end} stale={h.stale} />
        <span>Model: {profile.parameters[0]?.model_version ?? '—'}</span>
      </p>
      {h.as_of && profile.window_end < h.as_of && (
        <p className={styles.muted}>
          Profil {formatDate(profile.window_end)} gacha bo‘lgan kuzatuvlardan hisoblangan; narx qarorlari tarixi{' '}
          {formatDate(h.as_of)} gacha.
        </p>
      )}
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
          <tbody>
            {profile.parameters.map((p) => (
              <tr key={p.parameter_id}>
                <th scope="row">
                  {p.label_uz} <span className={styles.muted}>· {COMPONENT_LABEL[p.component]}</span>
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
                <td className={styles.num}>{formatNumber(p.n_obs)}</td>
                <td className={styles.wrap}>{p.note_uz ?? ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

export default function EntityPage() {
  const { entityId } = useParams()
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const dataset = params.get('dataset')
  const product = params.get('product')
  const priceType = params.get('price_type')
  const synthetic = params.get('eval') === '1'
  const datasetsQ = useObservationDatasets()
  const ds = datasetsQ.data?.find((d) => d.dataset_id === dataset)
  // The dataset's class is checked against the mode before any request; an unknown dataset is left to the server's
  // 422, and the class of every answer is checked again below.
  const blockedClass = ds && !classAllowed(ds.data_class, synthetic) ? ds.data_class : null
  const allowed = !datasetsQ.isPending && blockedClass === null
  const query: HistoryQuery | null =
    entityId && dataset && product && allowed
      ? { dataset_id: dataset, entity_id: entityId, product_key: product, price_type: priceType }
      : null
  const historyQ = useDecisionHistory(query)
  const profilesQ = useEntityProfiles(entityId, dataset, allowed)
  const h = historyQ.data
  const productLabel = ds?.product_keys.find((k) => k.product_key === product)
  const back = `/korxonalar?${new URLSearchParams({
    ...(dataset ? { dataset } : {}),
    ...(product ? { product } : {}),
    ...(params.get('eval') === '1' ? { eval: '1' } : {}),
  }).toString()}`

  useEffect(() => {
    document.title = h ? `${h.entity_label} · Market DNA` : 'Market DNA'
  }, [h])

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    next.set(key, value)
    setParams(next, { replace: true, state: location.state })
  }

  const crumbs = <Breadcrumbs items={[{ label: 'Korxonalar va Market DNA', href: back }, { label: h?.entity_label ?? entityId ?? '' }]} />

  if (!entityId || !dataset || !product) {
    return (
      <div className={styles.page}>
        {crumbs}
        <EmptyState
          headingLevel={1}
          icon="layer"
          title="Narx qatori tanlanmagan"
          description="Bu sahifa korxonalar ro‘yxatidan ochiladi: maʼlumotlar to‘plami va mahsulot havolada bo‘lishi kerak."
        />
      </div>
    )
  }
  const refused = blockedClass ?? (h && !classAllowed(h.context.provenance, synthetic) ? h.context.provenance : null)
  if (refused) {
    return (
      <div className={styles.page}>
        {crumbs}
        {refused === 'synthetic_evaluation' ? (
          <Notice tone="warning" title="Sintetik baholash maʼlumoti">
            Bu qator faqat sintetik baholash rejimida ko‘rsatiladi. Korxonalar ro‘yxatida rejimni yoqing.
          </Notice>
        ) : (
          <Notice tone="warning" title="Bu bo‘limda ko‘rsatilmaydi">
            Korxonalar bo‘limi kuzatilgan narxlarni (baholash rejimida sintetik namunani) ko‘rsatadi; simulyatsiya
            natijalari va baholangan parametrlar o‘z bo‘limlarida.
          </Notice>
        )}
      </div>
    )
  }
  if (datasetsQ.isPending || historyQ.isPending) {
    return (
      <div className={styles.page} role="status" aria-label="Narx qarorlari tarixi yuklanmoqda">
        {crumbs}
        <Skeleton shape="block" height="4rem" />
        <Skeleton shape="block" height="16rem" />
      </div>
    )
  }
  const offered = offeredPriceTypes(historyQ.error)
  if (offered.length > 0) {
    return (
      <div className={styles.page}>
        {crumbs}
        <PageHeader
          title={entityId ?? ''}
          description="Bu birlikda mahsulotning bir nechta narx turi bor: turlar aralashtirilmaydi. Minimal va maksimal narxlar e’lon qilingan chegaralar, do‘konning narx siyosati emas."
        />
        <div className={styles.filters}>
          <Select
            label="Narx turi"
            placeholder="Narx turini tanlang"
            selectedKey={null}
            options={offered.map((t) => ({ id: t, label: ds?.price_types.find((p) => p.price_type === t)?.label_uz ?? t }))}
            onSelectionChange={(key) => set('price_type', String(key))}
          />
        </div>
      </div>
    )
  }
  if (historyQ.isError || !h) {
    return (
      <div className={styles.page}>
        {crumbs}
        <ErrorState
          title="Narx qarorlari tarixi yuklanmadi"
          description={problemMessage(historyQ.error)}
          onRetry={() => historyQ.refetch()}
          isRetrying={historyQ.isFetching}
        />
      </div>
    )
  }

  const posted = h.series_kind === 'posted'
  const productName = productLabel?.spec_label ?? productLabel?.label ?? h.product_key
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
  return (
    <div className={styles.page}>
      {crumbs}
      <PageHeader
        title={h.entity_label}
        actions={hypotheses}
        eyebrow={`${productName}${h.price_type ? ` · ${h.price_type}` : ''}${h.unit_label ? ` · ${h.unit_label}` : ''}`}
        description="Narx qarorlari tarixi joriy snapshot bo‘yicha: har bir qaror asl qatorlari bilan. Bir vaqtli harakatlar — tekshiriladigan savol, kelishuv yoki qoidabuzarlik xulosasi emas."
        meta={
          <span className={styles.meta}>
            <DataClassBadge value={h.context.provenance} />
            <Badge size="sm" tone="neutral">
              {h.origin_label_uz}
            </Badge>
            <Badge size="sm" tone={posted ? 'neutral' : 'warning'}>
              {h.series_kind_label_uz}
            </Badge>
            {h.owner_id && <Badge size="sm">Egasi: {h.owner_id} · tasdiqlangan</Badge>}
            <AsOf date={h.as_of} stale={h.stale} />
          </span>
        }
      />
      <NonObservedNotice value={h.context.provenance} datasetLabel={h.context.dataset_label ?? undefined} />
      {h.stale && h.stale_reason_uz && (
        <Notice tone="warning" title="Maʼlumot eskirgan">
          {h.stale_reason_uz} Bu yerdagi ko‘rsatkichlar shu sanadagi holat, joriy holat emas.
        </Notice>
      )}

      {h.observations === 0 ? (
        <EmptyState
          icon="history"
          title="Bu do‘kon uchun kuzatuv yuklanmagan"
          description="Do‘konning o‘z narx tarixi faqat sotuvchi e’lon qilgan narxlar yoki CSV v1 orqali yuklangan kuzatuvlardan tuziladi; tuman yoki shahar o‘rtachasidan tuzilmaydi."
        />
      ) : (
        <>
          <Section title="Qisqacha" description={posted ? undefined : h.series_kind_label_uz}>
            <KeyFigures h={h} />
          </Section>
          <Section title={`Narx qarorlari (${formatNumber(h.decisions.length)})`}>
            {h.decisions.length === 0 ? (
              <p className={styles.muted}>Kuzatilgan davrda ikki qo‘shni davr orasida narx o‘zgarmagan.</p>
            ) : (
              <Decisions h={h} selected={params.get('decision')} onSelect={(date) => set('decision', date)} synthetic={synthetic} />
            )}
          </Section>
          <Section title={`Hujjatlangan hodisalar (${formatNumber(h.events.length)})`}>
            <Events h={h} />
          </Section>
          <Section title="Bir vaqtli harakatlar" description="Boshqa mustaqil birliklar shu kuni xuddi shu yo‘nalishda harakat qilganmi — tasodifdan ortiqmi.">
            <ParallelMoves h={h} />
          </Section>
        </>
      )}

      <Section title="DNK profili" description="Saqlangan oxirgi profil: parametrlar, ishonch oraliqlari va holati.">
        {profilesQ.isPending ? (
          <Skeleton shape="block" height="6rem" />
        ) : profilesQ.isError ? (
          <p className={styles.muted}>Profil yuklanmadi: {problemMessage(profilesQ.error)}</p>
        ) : (
          <Profile profile={profileFor(profilesQ.data, h.product_key, h.price_type)} h={h} />
        )}
      </Section>

      {h.limitations.length > 0 && (
        <Section title="Cheklovlar" level={3}>
          <ul className={styles.rows}>
            {h.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  )
}
