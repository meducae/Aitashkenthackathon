/**
 * One stored price explanation (/narx-izohi/:explanationId, GET /price-explanations/{id}): the observed movement
 * against the expected one, each factor's evidence state with its 95 % interval, the per-period path, the evidence
 * the data do not hold, the benchmark's membership and the model's chronological check. The run's class is checked on
 * the answer: the sample registry only in synthetic evaluation mode, simulation outputs never. The residual is what
 * the available data do not explain, never an overcharge or a probability of collusion.
 */
import { useEffect } from 'react'
import { useParams, useSearchParams } from 'react-router'
import { ApiProblem, problemMessage } from '../../api/client'
import {
  Breadcrumbs,
  ErrorState,
  NotFoundState,
  Notice,
  PageHeader,
  Section,
  Skeleton,
} from '../../design-system/components'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'
import { HypothesisEntry } from '../hypotheses/entry'
import { AsOf } from '../shared/AsOf'
import { DataClassBadge, NonObservedNotice } from '../shared/DataClassBadge'
import { isForbidden, useExplanation, type ExplanationOut } from './api'
import {
  benchmarkView,
  diagnosticRows,
  factorRows,
  logToPct,
  missingEvidence,
  modelCheck,
} from './explanation'
import { classAllowed } from './model'
import styles from './DnaPage.module.css'

const pct = (value: number | null | undefined, decimals = 1) => (value == null ? '—' : formatPercent(value, decimals))

function KeyFigures({ ex }: { ex: ExplanationOut }) {
  const pi = ex.prediction_interval
  const figures: { label: string; value: string; note?: string }[] = [
    {
      label: 'Kuzatilgan o‘zgarish',
      value: pct(ex.observed_change_pct),
      note: `${formatDate(ex.event_start)} – ${formatDate(ex.event_end)} hodisa oynasi`,
    },
    {
      label: 'Model kutgan o‘zgarish',
      value: pct(ex.expected_change_pct),
      note:
        pi?.ci_low != null && pi.ci_high != null
          ? `95 % prognoz oralig‘i: ${pct(pi.ci_low)} … ${pct(pi.ci_high)}`
          : 'prognoz oralig‘i yo‘q',
    },
    {
      label: 'Tushuntirilmagan qoldiq',
      value: pct(ex.residual_change_pct),
      note: 'mavjud maʼlumot izohlamagan qism; ustama yoki kelishuv ehtimoli emas',
    },
  ]
  return (
    <div className={styles.panel}>
      <AsOf date={ex.context.as_of} />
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

function Factors({ ex }: { ex: ExplanationOut }) {
  const rows = factorRows(ex)
  return (
    <Section
      title="Omillar va dalil holati"
      description="Hissa log punktlarda baholanib foizga aylantiriladi; foizlar qo‘shilmaydi. Holat 95 % oraliq bo‘yicha: oraliq nolni o‘z ichiga olsa, dalil yetarli emas."
    >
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
    </Section>
  )
}

function Path({ ex }: { ex: ExplanationOut }) {
  if (ex.path.length === 0) {
    return (
      <Section title="Davrlar bo‘yicha yo‘l">
        <p className={styles.muted}>Bu izoh davrlar bo‘yicha yo‘l saqlanishidan oldin hisoblangan.</p>
      </Section>
    )
  }
  return (
    <Section
      title="Davrlar bo‘yicha yo‘l"
      description="Har bir davr bazaviy davrga nisbatan, yig‘ma. Kuzatuv bo‘lmagan davr bo‘sh qoladi, to‘ldirilmaydi."
    >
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
    </Section>
  )
}

function Missing({ ex }: { ex: ExplanationOut }) {
  const items = missingEvidence(ex)
  if (items.length === 0) return null
  return (
    <Section
      title="Qo‘shimcha dalil kerak"
      description="Bu omillar baholanmadi: ularsiz raqobatlashuvchi izohlarni ajratib bo‘lmaydi. Maʼlumot yo‘qligi gipotezaga qarshi dalil emas."
    >
      <ul className={styles.list}>
        {items.map((m, i) => (
          <li key={`${m.factor}:${i}`}>
            <strong>{m.label}</strong>: {m.need}
          </li>
        ))}
      </ul>
    </Section>
  )
}

function Benchmark({ ex }: { ex: ExplanationOut }) {
  const b = benchmarkView(ex)
  if (!b.rule && b.members.length === 0) return null
  return (
    <Section title="Taqqoslash guruhi (benchmark)" description={b.rule ?? undefined}>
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
    </Section>
  )
}

function ModelCheckSection({ ex }: { ex: ExplanationOut }) {
  const check = modelCheck(ex)
  const rows = diagnosticRows(ex)
  return (
    <Section title="Model tekshiruvi" description={`Model versiyasi: ${ex.model_version}`}>
      <p>
        {check.kind === 'beats'
          ? `Xronologik (rolling-origin) tekshiruvda model faqat drift prognozidan ${formatPercent(check.skill * 100, 1, false)} aniqroq.`
          : check.kind === 'no_better'
            ? 'Xronologik (rolling-origin) tekshiruvda model faqat drift prognozidan aniqroq emas: omillar hissasini ehtiyotkorlik bilan o‘qing.'
            : `Xronologik tekshiruv natijasi yo‘q${check.reason ? `: ${check.reason}` : '.'}`}
      </p>
      {rows.length > 0 && (
        <dl className={styles.facts}>
          {rows.map((r) => (
            <div key={r.key}>
              <dt>{r.label}</dt>
              <dd>{typeof r.value === 'number' ? formatNumber(r.value, Number.isInteger(r.value) ? 0 : 4) : r.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </Section>
  )
}

export default function ExplanationPage() {
  const { explanationId } = useParams()
  const [params] = useSearchParams()
  const synthetic = params.get('eval') === '1'
  const runQ = useExplanation(explanationId)
  const ex = runQ.data
  const back = `/narx-izohi${synthetic ? '?eval=1' : ''}`
  const shown = ex !== undefined && classAllowed(ex.context.provenance, synthetic)
  const who = ex && shown ? (ex.entity_label ?? 'Bozor medianasi') : ''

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
    return (
      <div className={styles.page}>
        {crumbs}
        {dataClass === 'synthetic_evaluation' ? (
          <Notice tone="warning" title="Sintetik baholash maʼlumoti">
            Bu izoh sintetik baholash to‘plamida hisoblangan va faqat baholash rejimida ko‘rsatiladi.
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

  const caseId = params.get('case')
  const hypotheses = caseId ? (
    <HypothesisEntry caseId={caseId} />
  ) : (
    <HypothesisEntry
      scope={{
        title: `${who} · ${ex.product_key}: narx izohi`,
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
        eyebrow={`${ex.product_key} · ${formatDate(ex.event_start)} – ${formatDate(ex.event_end)}`}
        actions={hypotheses}
      />
      <p className={styles.meta}>
        <DataClassBadge value={dataClass} />
        <span>{ex.context.dataset_label}</span>
        {ex.unit_label && <span>narx birligi: {ex.unit_label}</span>}
      </p>
      <NonObservedNotice value={dataClass} datasetLabel={ex.context.dataset_label} />
      <KeyFigures ex={ex} />
      {!ex.decomposition_valid && (
        <Notice tone="warning" title="Narx o‘zgarishi tarkibiy qismlarga ajratilmadi">
          {ex.limitations[0] ?? 'Model baholanmadi.'}
        </Notice>
      )}
      <Factors ex={ex} />
      <Path ex={ex} />
      <Missing ex={ex} />
      <Benchmark ex={ex} />
      <ModelCheckSection ex={ex} />
      {ex.limitations.length > 0 && (
        <Section title="Cheklovlar">
          <ul className={styles.list}>
            {ex.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  )
}
