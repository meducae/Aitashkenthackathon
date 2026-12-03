/**
 * One stored price explanation (/narx-izohi/:explanationId, GET /price-explanations/{id}): the observed movement
 * against the expected one, each factor's evidence state with its 95 % interval, the per-period path, the evidence
 * the data do not hold, the benchmark's membership and the model's chronological check. The run's class is checked on
 * the answer: the sample registry only in synthetic evaluation mode, simulation outputs never. The residual is what
 * the available data do not explain, never an overcharge or a probability of collusion.
 */
import { modelLabel } from '../hypotheses/model'
import { useEffect } from 'react'
import { useParams, useSearchParams } from 'react-router'
import { ApiProblem, problemMessage } from '../../api/client'
import {
  Breadcrumbs,
  DemoBadge,
  ErrorState,
  Link,
  NotFoundState,
  Notice,
  PageHeader,
  Skeleton,
} from '../../design-system/components'
import { Kpi, KpiStrip, PageGrid, Panel, Region } from '../../design-system/layout'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'
import { FactorWaterfallBlock, ObservedExpectedBlock, fromExplanation } from '../hypotheses/blocks'
import { HypothesisEntry } from '../hypotheses/entry'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { isForbidden, useExplanation, useObservationDatasets, type ExplanationOut } from './api'
import {
  benchmarkView,
  comparisonRows,
  diagnosticRows,
  factorRows,
  logToPct,
  missingEvidence,
  modelCheck,
  RECONCILE_TOL,
  reconciliation,
  runObserved,
  runShown,
  VERDICT_LABEL,
  type ComparisonRow,
} from './explanation'
import styles from './DnaPage.module.css'

const pct = (value: number | null | undefined, decimals = 1) => (value == null ? '—' : formatPercent(value, decimals))

function KeyFigures({ ex }: { ex: ExplanationOut }) {
  const pi = ex.prediction_interval
  return (
    <KpiStrip label="Narx o‘zgarishi">
      <Kpi
        label="Kuzatilgan o‘zgarish"
        value={pct(ex.observed_change_pct)}
        meta={`${formatDate(ex.event_start)} – ${formatDate(ex.event_end)}`}
      />
      <Kpi
        label="Model kutgan o‘zgarish"
        value={pct(ex.expected_change_pct)}
        meta={pi?.ci_low != null && pi.ci_high != null ? `95 % prognoz oralig‘i: ${pct(pi.ci_low)} … ${pct(pi.ci_high)}` : 'prognoz oralig‘i yo‘q'}
      />
      <Kpi label="Tushuntirilmagan qoldiq" value={pct(ex.residual_change_pct)} meta="ustama yoki kelishuv ehtimoli emas" />
    </KpiStrip>
  )
}

function Factors({ ex }: { ex: ExplanationOut }) {
  const rows = factorRows(ex)
  return (
    <Panel level="secondary" title="Omillar va dalil holati" meta="hissa log punktda; foizlar qo‘shilmaydi">
      <div className={styles.tableScroll}>
        <table className={styles.table}>
          <caption className={styles.srOnly}>Omillar va dalil holati</caption>
          <thead>
            <tr>
              <th scope="col">Omil</th>
              <th scope="col">Turi</th>
              <th scope="col">Dalil holati</th>
              <th scope="col" className={styles.num}>
                Hissa
              </th>
              <th scope="col">95 % oraliq</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.factor}>
                <th scope="row">{r.label}</th>
                <td>{r.factorClass}</td>
                <td>
                  {r.stateLabel}
                  {r.minorShare != null && <span className={styles.muted}> · kichik hissa</span>}
                  {r.state === 'not_evaluated' && r.reason && <div className={styles.muted}>{r.reason}</div>}
                </td>
                <td className={styles.num}>{pct(r.contributionPct, 2)}</td>
                <td>{r.lowPct != null && r.highPct != null ? `${pct(r.lowPct, 2)} … ${pct(r.highPct, 2)}` : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}

function Path({ ex }: { ex: ExplanationOut }) {
  if (ex.path.length === 0) {
    return (
      <Panel level="secondary" title="Davrlar bo‘yicha yo‘l">
        <p className={styles.muted}>Bu izoh davrlar bo‘yicha yo‘l saqlanishidan oldin hisoblangan.</p>
      </Panel>
    )
  }
  return (
    <Panel level="secondary" title="Davrlar bo‘yicha yo‘l" meta="bazaviy davrga nisbatan; bo‘sh davr to‘ldirilmaydi">
      <div className={styles.tableScroll}>
        <table className={styles.table}>
          <caption className={styles.srOnly}>Kuzatilgan va kutilgan yo‘l</caption>
          <thead>
            <tr>
              <th scope="col">Davr</th>
              <th scope="col" className={styles.num}>
                Kuzatuvlar
              </th>
              <th scope="col" className={styles.num}>
                Kuzatilgan
              </th>
              <th scope="col" className={styles.num}>
                Kutilgan
              </th>
              <th scope="col">95 % oraliq</th>
              <th scope="col" className={styles.num}>
                Qoldiq
              </th>
            </tr>
          </thead>
          <tbody>
            {ex.path.map((step, i) => (
              <tr key={step.period}>
                <th scope="row">
                  {formatDate(step.period)}
                  {i === 0 && <span className={styles.muted}> · baza</span>}
                </th>
                <td className={styles.num}>{formatNumber(step.n_obs)}</td>
                <td className={styles.num}>{pct(logToPct(step.observed_log), 2)}</td>
                <td className={styles.num}>{pct(logToPct(step.expected_log), 2)}</td>
                <td>
                  {step.expected_low_log != null && step.expected_high_log != null
                    ? `${pct(logToPct(step.expected_low_log), 2)} … ${pct(logToPct(step.expected_high_log), 2)}`
                    : '—'}
                </td>
                <td className={styles.num}>{pct(logToPct(step.residual_log), 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}

function Missing({ ex }: { ex: ExplanationOut }) {
  const items = missingEvidence(ex)
  if (items.length === 0) return null
  return (
    <Panel level="secondary" title="Qo‘shimcha dalil kerak" meta="yo‘q maʼlumot gipotezaga qarshi dalil emas">
      <ul className={styles.list}>
        {items.map((m, i) => (
          <li key={`${m.factor}:${i}`}>
            <strong>{m.label}</strong>: {m.need}
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function Benchmark({ ex }: { ex: ExplanationOut }) {
  const b = benchmarkView(ex)
  if (!b.rule && b.members.length === 0) return null
  return (
    <Panel level="secondary" title="Taqqoslash guruhi (benchmark)">
      {b.rule && <p className={styles.muted}>{b.rule}</p>}
      {b.members.length > 0 ? (
        <ul className={styles.list}>
          {b.members.map((m) => (
            <li key={m.unit}>
              <strong>{m.unit}</strong>
              {m.entities && <span className={styles.muted}> · {m.entities}</span>}
            </li>
          ))}
        </ul>
      ) : (
        <p className={styles.muted}>Guruhda mustaqil birlik yo‘q.</p>
      )}
      {(b.observedPct != null || b.minMembers != null) && (
        <p className={styles.muted}>
          {b.observedPct != null && `Guruh medianasi o‘zgarishi: ${pct(b.observedPct)}`}
          {b.observedPct != null && b.minMembers != null && ' · '}
          {b.minMembers != null && `hodisa davrlarida kamida ${formatNumber(b.minMembers)} ta birlik`}
        </p>
      )}
      {b.excluded.length > 0 && (
        <p className={styles.muted}>
          Kirmagan: {b.excluded.map((e) => `${e.entity} (${e.reason})`).join('; ')}
        </p>
      )}
    </Panel>
  )
}

/** Directive 09 §10: the driver model against simple baselines on the same chronological origins. */
function Comparison({ ex, rows }: { ex: ExplanationOut; rows: ComparisonRow[] }) {
  return (
    <>
      <p>
        {ex.attribution_defensible === false
          ? ex.attribution_note_uz
          : 'Bir xil xronologik tekshiruv nuqtalarida omillar modeli oddiy modellar bilan solishtirildi.'}
      </p>
      <div className={styles.tableScroll}>
        <table className={`${styles.table} ${styles.compare}`}>
          <caption className={styles.srOnly}>Modellar taqqoslovi</caption>
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col" className={styles.num}>
                Xato
              </th>
              <th scope="col">Natija</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.model}>
                <th scope="row">{r.label}</th>
                <td className={styles.num}>
                  {r.verdict === 'base' ? formatNumber(r.rmse, 5) : r.relativePct == null ? '—' : formatPercent(r.relativePct, 0)}
                </td>
                <td>
                  {VERDICT_LABEL[r.verdict]}
                  {r.note && <div className={styles.muted}>{r.note}</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className={styles.muted}>
        Xato: namunadan tashqari RMSE (log), boshqa modellarda omillar modeliga nisbatan; {formatNumber(rows[0]?.n ?? 0)} ta nuqta.
      </p>
    </>
  )
}

function ModelCheckSection({ ex }: { ex: ExplanationOut }) {
  const check = modelCheck(ex)
  const rows = diagnosticRows(ex)
  const rec = reconciliation(ex)
  const compared = comparisonRows(ex)
  return (
    <Panel level="secondary" title="Model tekshiruvi" meta={<span title={ex.model_version}>{modelLabel(ex.model_version)}</span>}>
      {compared.length > 0 ? <Comparison ex={ex} rows={compared} /> : (
      <p>
        {check.kind === 'beats'
          ? `Xronologik (rolling-origin) tekshiruvda model faqat drift prognozidan ${formatPercent(check.skill * 100, 1, false)} aniqroq.`
          : check.kind === 'no_better'
            ? 'Xronologik (rolling-origin) tekshiruvda model faqat drift prognozidan aniqroq emas: omillar hissasini ehtiyotkorlik bilan o‘qing.'
            : `Xronologik tekshiruv natijasi yo‘q${check.reason ? `: ${check.reason}` : '.'}`}
      </p>
      )}
      {(rows.length > 0 || rec) && (
        <dl className={styles.facts}>
          {rec && (
            <div>
              <dt>Yig‘indi tekshiruvi (log punkt)</dt>
              <dd>
                farq {formatNumber(Math.abs(rec.diff), 6)} · chegara {formatNumber(RECONCILE_TOL, 6)}
                {rec.ok ? '' : ' · mos emas'}
              </dd>
            </div>
          )}
          {rows.map((r) => (
            <div key={r.key}>
              <dt>{r.label}</dt>
              <dd>{typeof r.value === 'number' ? formatNumber(r.value, Number.isInteger(r.value) ? 0 : 4) : r.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </Panel>
  )
}

export default function ExplanationPage() {
  const { explanationId } = useParams()
  const [params] = useSearchParams()
  const synthetic = params.get('eval') === '1'
  const runQ = useExplanation(explanationId)
  const datasetsQ = useObservationDatasets() // the run's dataset, for the source its terms require (decision 54)
  const ex = runQ.data
  const back = `/narx-izohi${synthetic ? '?eval=1' : ''}`
  // The run's class is its output class: estimated_parameters for a run on observed prices.
  const shown = ex !== undefined && runShown(ex.context.provenance, synthetic) && !ex.context.demo
  // A run without a unit explains the market series (the server's «bozor qatori»): a published average or the units' median.
  const who = ex && shown ? (ex.entity_label ?? 'Bozor qatori') : ''

  useEffect(() => {
    document.title = who ? `${who}: narx izohi` : 'Narx izohi'
  }, [who])

  const crumbs = <Breadcrumbs items={[{ label: 'Narx izohi', href: back }, { label: who || 'Izoh' }]} />

  if (runQ.isPending) {
    return (
      <div className={styles.page} role="status" aria-label="Izoh yuklanmoqda">
        {crumbs}
        <Skeleton shape="block" height="16rem" />
      </div>
    )
  }
  if (runQ.isError) {
    const notFound = runQ.error instanceof ApiProblem && runQ.error.status === 404
    return (
      <div className={styles.page}>
        {crumbs}
        {notFound ? (
          <NotFoundState backHref={back} backLabel="Narx izohiga qaytish" title="Izoh topilmadi" />
        ) : isForbidden(runQ.error) ? (
          <Notice tone="warning" title="Ruxsat yo‘q">
            Bu bo‘lim uchun “market.read” huquqi kerak.
          </Notice>
        ) : (
          <ErrorState
            title="Izoh yuklanmadi"
            description={problemMessage(runQ.error)}
            onRetry={() => runQ.refetch()}
            isRetrying={runQ.isFetching}
          />
        )}
      </div>
    )
  }
  if (!ex) return null
  const dataClass = ex.context.provenance
  if (!shown) {
    // A way into the mode that shows this class, never a mixed screen; a withheld run names nothing of itself.
    const run = `/narx-izohi/${encodeURIComponent(ex.id)}`
    return (
      <div className={styles.page}>
        {crumbs}
        <PageHeader title="Narx izohi" />
        {ex.context.demo ? (
          <Notice tone="warning" title="Bu bo‘limda ko‘rsatilmaydi">
            Sintetik demo maʼlumotlar faqat simulyatsiya va baholashda ishlatiladi.
          </Notice>
        ) : dataClass === 'synthetic_evaluation' ? (
          <Notice tone="warning" title="Sintetik baholash maʼlumoti">
            Bu izoh faqat baholash rejimida ko‘rsatiladi. <Link href={`${run}?eval=1`}>Baholash rejimida ochish</Link>
          </Notice>
        ) : runObserved(dataClass) ? (
          <Notice tone="warning" title="Kuzatilgan maʼlumot">
            Baholash rejimida faqat sintetik namuna ko‘rsatiladi. <Link href={run}>Kuzatilgan narxlar bilan ochish</Link>
          </Notice>
        ) : (
          <Notice tone="warning" title="Bu bo‘limda ko‘rsatilmaydi">
            Narx izohi kuzatilgan narxlarni (baholash rejimida sintetik namunani) ko‘rsatadi; simulyatsiya natijalari
            o‘z bo‘limida.
          </Notice>
        )}
      </div>
    )
  }

  const runDataset = datasetsQ.data?.find((d) => d.dataset_id === ex.context.dataset_id)
  // The product as the dataset names it; the key only until the datasets arrive (or for a product they no longer list).
  const product = runDataset?.product_keys.find((p) => p.product_key === ex.product_key)?.label ?? ex.product_key
  const caseId = params.get('case')
  const main = ex.path.length > 0 || ex.decomposition_valid
  const reconciled = reconciliation(ex)?.ok
  const hypotheses = caseId ? (
    <HypothesisEntry caseId={caseId} />
  ) : (
    <HypothesisEntry
      scope={{
        title: `${who} · ${product}: narx izohi`,
        summary: `${who} narxining ${formatDate(ex.event_start)} – ${formatDate(ex.event_end)} o‘zgarishi bo‘yicha raqobatlashuvchi izohlarni tekshirish.`,
        dataset_id: ex.context.dataset_id,
        product_key: ex.product_key,
        period_start: ex.event_start,
        period_end: ex.event_end,
        data_class: dataClass,
      }}
    />
  )

  return (
    <div className={styles.page}>
      {crumbs}
      <PageHeader
        title={`${who}: narx izohi`}
        eyebrow={`${product} · ${formatDate(ex.event_start)} – ${formatDate(ex.event_end)}`}
        actions={hypotheses}
      />
      <p className={styles.meta}>
        <DataClassBadge value={dataClass} />
        {ex.context.demo && <DemoBadge />}
        <span>{ex.context.dataset_label}</span>
        {ex.unit_label && <span>narx birligi: {ex.unit_label}</span>}
        {/* The source's link only for its own observations: the organizer's synthetic sample is not uzex.uz data. */}
        <SourceLink url={runObserved(dataClass) ? runDataset?.source_url : null} />
      </p>
      <NonObservedNotice value={dataClass} datasetLabel={ex.context.dataset_label} />
      <KeyFigures ex={ex} />
      {!ex.decomposition_valid && (
        <Notice tone="warning" title="Narx o‘zgarishi tarkibiy qismlarga ajratilmadi">
          {ex.limitations[0] ?? 'Model baholanmadi.'}
        </Notice>
      )}
      <PageGrid>
        {main && (
          <Region span={8}>
            <div className={styles.detail}>
              {ex.path.length > 0 && (
                // Observed and expected from the one model run, cumulative from the base; gaps stay gaps.
                <Panel level="primary" title="Kuzatilgan va kutilgan yo‘l">
                  <ObservedExpectedBlock {...fromExplanation(ex)} />
                </Panel>
              )}
              {ex.decomposition_valid && (
                // The waterfall only where it is defensible (directive 09 §10): the decomposition adds up and the
                // drivers forecast better than drift out of sample; otherwise the reason stands in its place.
                <Panel level="primary" title="Omillar hissasi">
                  {ex.attribution_defensible === false ? (
                    <Notice tone="info" title="Omillar bo‘yicha taqsimot ko‘rsatilmaydi">
                      {ex.attribution_note_uz}
                    </Notice>
                  ) : reconciled === false ? (
                    <Notice tone="warning" title="Hissalar yig‘indisi mos kelmadi">
                      Ko‘rsatilgan hissalar va qoldiq kuzatilgan o‘zgarishga teng emas: taqsimot ko‘rsatilmaydi.
                    </Notice>
                  ) : (
                    <FactorWaterfallBlock explanation={ex} />
                  )}
                </Panel>
              )}
              {/* The factor table fills the main column beside the model check and the missing evidence. */}
              <Factors ex={ex} />
            </div>
          </Region>
        )}
        <Region span={main ? 4 : 12}>
          <div className={styles.detail}>
            <ModelCheckSection ex={ex} />
            <Missing ex={ex} />
          </div>
        </Region>
      </PageGrid>
      {!main && <Factors ex={ex} />}
      <Path ex={ex} />
      <Benchmark ex={ex} />
      {ex.limitations.length > 0 && (
        <Panel level="utility" title="Cheklovlar" headingLevel={3}>
          <ul className={styles.rows}>
            {ex.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  )
}
