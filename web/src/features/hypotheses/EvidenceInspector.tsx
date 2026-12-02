/**
 * Region 4, the evidence inspector of one hypothesis evaluation: why it has its two statuses, the analytical tests,
 * every evidence item by its relationship (with its dataset, method, period, model version, limitations and the
 * original rows through /sources/lineage), evidence shared with other hypotheses (never an independent confirmation),
 * what is missing, and the analysts' review history. Hypotheses named anywhere here open with one press.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, Notice, Select, TextArea } from '../../design-system/components'
import { formatDate, formatDateTime, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { useEvaluation, useReviewEvaluation } from './api'
import type { EvidenceGraph, EvidenceItem, EvidenceLink, HypothesisEvaluation } from './contract.draft'
import { AVAILABILITY_UZ, EPISTEMIC_UZ, RELATIONSHIP_UZ, type Relationship } from './model'
import { ObservationLineage } from './ObservationLineage'
import { QueryBlock, Region, RetrospectiveLabel, StatusBadge } from './parts'
import { assessmentOf, EVALUATION_STATUS } from './status'
import styles from './HypothesesPage.module.css'

const OUTCOME_UZ: Record<string, string> = {
  supports: 'qo‘llab-quvvatlaydi',
  consistent: 'zid emas',
  contradicts: 'zid',
  inconclusive: 'xulosa yo‘q',
  not_run: 'bajarilmadi',
}

const REVIEW_KIND_UZ: Record<string, string> = {
  note: 'Izoh',
  accepted_for_case: 'Tekshiruv uchun qabul qilindi',
  disputed: 'E’tiroz',
  needs_rerun: 'Qayta hisoblash kerak',
}

export function EvidenceInspector({
  caseId,
  evaluationId,
  graph,
  canWrite,
  onSelectHypothesis,
}: {
  caseId: string
  evaluationId: string | null
  graph: EvidenceGraph | undefined
  canWrite: boolean
  onSelectHypothesis: (id: string) => void
}) {
  const q = useEvaluation(evaluationId)
  return (
    <Region id="dalillar" no={4} title="Dalillar inspektori">
      {!evaluationId ? (
        <p className={styles.muted}>Matritsadan gipotezani tanlang: uning dalillari, testlari va manba qatorlari shu yerda ochiladi.</p>
      ) : (
        <QueryBlock q={q} label="Baholash" height="16rem">
          {(ev) => <EvaluationDetail caseId={caseId} ev={ev} graph={graph} canWrite={canWrite} onSelectHypothesis={onSelectHypothesis} />}
        </QueryBlock>
      )}
    </Region>
  )
}

function HypothesisChip({ id, onSelect }: { id: string; onSelect: (id: string) => void }) {
  return (
    <button type="button" className={styles.chip} onClick={() => onSelect(id)}>
      {id}
    </button>
  )
}

function EvaluationDetail({
  caseId,
  ev,
  graph,
  canWrite,
  onSelectHypothesis,
}: {
  caseId: string
  ev: HypothesisEvaluation
  graph: EvidenceGraph | undefined
  canWrite: boolean
  onSelectHypothesis: (id: string) => void
}) {
  const items = new Map((graph?.evidence ?? []).map((e) => [e.evidence_id, e]))
  const status = EVALUATION_STATUS[ev.evaluation_status]
  const assessment = assessmentOf(ev.evaluation_status, ev.evidence_assessment)
  const groups: [string, EvidenceLink[]][] = [
    ['Qo‘llab-quvvatlovchi dalillar', ev.supporting_evidence],
    ['Zid dalillar', ev.contradicting_evidence],
    ['Zid bo‘lmagan dalillar', ev.consistent_evidence],
    ['Hal qilinmagan dalillar', ev.unresolved_evidence],
  ]
  const missing = ev.required_data.filter((r) => !r.met)
  return (
    <div className={styles.form}>
      <h3 className={styles.subhead}>
        {ev.hypothesis_id} · {ev.title_uz} <span className={styles.muted}>v{ev.hypothesis_version}</span>
      </h3>
      <p className={styles.text}>{ev.mechanism_uz}</p>
      <dl className={styles.facts}>
        <div>
          <dt>Baholash holati</dt>
          <dd>
            <StatusBadge p={status} />
            <span className={styles.muted}> {status.meaning}</span>
          </dd>
        </div>
        <div>
          <dt>Dalil bahosi</dt>
          <dd>
            <StatusBadge p={assessment} />
            <span className={styles.muted}> {assessment.meaning}</span>
          </dd>
        </div>
      </dl>
      {ev.retrospective && <RetrospectiveLabel reasons={ev.retrospective_reasons_uz} />}
      <p className={styles.text}>{ev.status_reason_uz}</p>
      <p className={styles.note}>Qo‘llanilishi: {ev.applicability_reason_uz}</p>
      {(ev.gated_by ?? []).length > 0 && (
        <Notice tone="warning" title="Boshqa gipoteza natijasi bu baholashni to‘xtatdi">
          <span className={styles.inline}>
            {(ev.gated_by ?? []).map((h) => (
              <HypothesisChip key={h} id={h} onSelect={onSelectHypothesis} />
            ))}
            — ma’lumot yaxlitligi yoki mahsulot mosligi hal bo‘lmaguncha bu gipoteza baholanmaydi.
          </span>
        </Notice>
      )}
      <p className={styles.note}>
        Usul <code className={styles.code}>{ev.method_id}@{ev.method_version}</code> · metodika {ev.methodology_version} · holat sanasi{' '}
        {formatDate(ev.as_of)} · {formatNumber(ev.source_observation_count)} ta manba kuzatuvi · natija sha256{' '}
        <code className={styles.code}>{ev.result_sha256.slice(0, 12)}</code>
      </p>

      {ev.tests.length > 0 && (
        <>
          <h4 className={styles.subhead}>Analitik testlar</h4>
          <div className={styles.frame} role="region" aria-label="Analitik testlar" tabIndex={0}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">Test</th>
                  <th scope="col">Natija</th>
                  <th scope="col">Sabab</th>
                  <th scope="col">Statistikalar</th>
                </tr>
              </thead>
              <tbody>
                {ev.tests.map((t) => (
                  <tr key={t.test_id}>
                    <th scope="row">
                      {t.label_uz}
                      <br />
                      <code className={styles.code}>
                        {t.method_id}@{t.method_version}
                      </code>
                    </th>
                    <td>{OUTCOME_UZ[t.outcome] ?? t.outcome}</td>
                    <td>{t.reason_uz}</td>
                    <td>
                      <code className={styles.code}>
                        {Object.entries(t.statistics)
                          .map(([k, v]) => `${k}=${typeof v === 'number' ? formatNumber(v, 4) : String(v)}`)
                          .join(' · ')}
                      </code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {ev.computed_metrics.length > 0 && (
        <>
          <h4 className={styles.subhead}>Hisoblangan ko‘rsatkichlar</h4>
          <ul className={styles.plain}>
            {ev.computed_metrics.map((m) => (
              <li key={m.name} className={styles.text}>
                {m.label_uz}: <strong>{typeof m.value === 'number' ? formatNumber(m.value, 4) : String(m.value ?? '–')}</strong>
                {m.unit ? ` ${m.unit}` : ''}
                {m.interval?.ci_low != null && m.interval.ci_high != null
                  ? ` (${formatNumber((m.interval.level ?? 0) * 100)} % oraliq ${formatNumber(m.interval.ci_low, 4)} … ${formatNumber(m.interval.ci_high, 4)})`
                  : ''}
                <span className={styles.muted}> · dalil {m.evidence_id.slice(0, 8)}</span>
              </li>
            ))}
          </ul>
        </>
      )}

      {groups.map(([title, links]) =>
        links.length === 0 ? null : (
          <section key={title} aria-label={title} className={styles.form}>
            <h4 className={styles.subhead}>
              {title} ({formatNumber(links.length)})
            </h4>
            {links.map((l) => (
              <EvidenceBlock key={l.evidence_id} link={l} item={items.get(l.evidence_id)} onSelectHypothesis={onSelectHypothesis} />
            ))}
          </section>
        ),
      )}

      {missing.length > 0 && (
        <>
          <h4 className={styles.subhead}>Yetishmayotgan ma’lumot</h4>
          <p className={styles.note}>Yetishmayotgan ma’lumot gipotezaga qarshi dalil sifatida ishlatilmaydi.</p>
          <ul className={styles.plain}>
            {missing.map((m) => (
              <li key={m.requirement_id} className={styles.text}>
                {m.label_uz} <span className={styles.muted}>· {AVAILABILITY_UZ[m.availability]}</span>
                <br />
                <span className={styles.muted}>{m.detail_uz}</span>
              </li>
            ))}
          </ul>
        </>
      )}

      {ev.uncertainty.length > 0 && (
        <>
          <h4 className={styles.subhead}>Noaniqlik</h4>
          <ul className={styles.list}>
            {ev.uncertainty.map((u, i) => (
              <li key={`${u.kind}:${i}`}>
                {u.label_uz}
                {u.low != null && u.high != null ? `: ${formatNumber(u.low, 2)} … ${formatNumber(u.high, 2)}${u.unit ? ` ${u.unit}` : ''}` : ''}
                {u.level != null ? ` (${formatNumber(u.level * 100)} %)` : ''}
                {u.note_uz ? <span className={styles.muted}> · {u.note_uz}</span> : null}
              </li>
            ))}
          </ul>
        </>
      )}

      {ev.competing_hypothesis_ids.length > 0 && (
        <p className={styles.inline}>
          <span className={styles.muted}>Raqobatdosh tushuntirishlar:</span>
          {ev.competing_hypothesis_ids.map((h) => (
            <HypothesisChip key={h} id={h} onSelect={onSelectHypothesis} />
          ))}
        </p>
      )}
      {ev.confounding_factors_uz.length > 0 && (
        <>
          <h4 className={styles.subhead}>Chalg‘ituvchi omillar</h4>
          <ul className={styles.list}>
            {ev.confounding_factors_uz.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </>
      )}
      {ev.limitations_uz.length > 0 && (
        <>
          <h4 className={styles.subhead}>Cheklovlar</h4>
          <ul className={styles.list}>
            {ev.limitations_uz.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </>
      )}

      <Reviews caseId={caseId} ev={ev} canWrite={canWrite} />
    </div>
  )
}

function EvidenceBlock({ link, item, onSelectHypothesis }: { link: EvidenceLink; item: EvidenceItem | undefined; onSelectHypothesis: (id: string) => void }) {
  const [open, setOpen] = useState(false)
  if (!item) {
    return (
      <div className={styles.item}>
        <p className={styles.muted}>Dalil {link.evidence_id.slice(0, 8)} bu ishga tushirishning dalil grafigida topilmadi.</p>
      </div>
    )
  }
  const values = Object.entries(item.values)
  return (
    <div className={styles.item}>
      <p className={styles.itemTitle}>{item.title_uz}</p>
      <p className={styles.inline}>
        <Badge size="sm" tone="neutral">
          {RELATIONSHIP_UZ[link.relationship as Relationship] ?? link.relationship}
        </Badge>
        <Badge size="sm" tone="neutral">
          {EPISTEMIC_UZ[item.epistemic_type] ?? item.epistemic_type}
        </Badge>
        <DataClassBadge value={item.data_class} size="sm" />
        {!link.independent && (
          <Badge size="sm" tone="warning" icon="layer">
            Mustaqil emas
          </Badge>
        )}
      </p>
      {(link.shared_with ?? []).length > 0 && (
        <p className={styles.inline}>
          <span className={styles.muted}>Bu dalil yana sanaladi:</span>
          {(link.shared_with ?? []).map((h) => (
            <HypothesisChip key={h} id={h} onSelect={onSelectHypothesis} />
          ))}
          <span className={styles.muted}>— bitta dalil, mustaqil tasdiq sifatida qayta sanalmaydi.</span>
        </p>
      )}
      {values.length > 0 && (
        <p className={styles.text}>
          {values.map(([k, v]) => (
            <span key={k}>
              <code className={styles.code}>{k}</code> {typeof v === 'number' ? formatNumber(v, 4) : String(v ?? '–')}
              {item.units?.[k] ? ` ${item.units[k]}` : ''}{' '}
            </span>
          ))}
        </p>
      )}
      <p className={styles.note}>
        {item.dataset_id ? (
          <>
            Ma’lumotlar to‘plami <code className={styles.code}>{item.dataset_id}</code>
            {item.dataset_version?.snapshot_id ? ` · snapshot ${item.dataset_version.snapshot_id.slice(0, 8)}` : ''}
            {' · '}
          </>
        ) : null}
        {item.observation_period ? `davr ${formatDate(item.observation_period.start)} – ${formatDate(item.observation_period.end)} · ` : ''}
        {item.method_id ? `usul ${item.method_id}@${item.method_version ?? '–'} · ` : ''}
        {item.model_version ? `model ${item.model_version} · ` : ''}
        sha256 <code className={styles.code}>{item.content_sha256.slice(0, 12)}</code>
      </p>
      {(item.limitations_uz ?? []).length > 0 && (
        <ul className={styles.list}>
          {(item.limitations_uz ?? []).map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      )}
      <OpenOriginal item={item} open={open} onToggle={() => setOpen((o) => !o)} />
    </div>
  )
}

/** Opens the original: the source rows (lineage), or names the stored analysis the item is. */
function OpenOriginal({ item, open, onToggle }: { item: EvidenceItem; open: boolean; onToggle: () => void }) {
  const ref = item.open_ref
  const ids = ref.observation_ids ?? []
  const count = item.observation_count ?? ids.length
  if (ref.kind === 'lineage' && ref.dataset_id) {
    return (
      <>
        <Button size="sm" variant="tertiary" iconStart={open ? 'chevron-up' : 'chevron-down'} onPress={onToggle} aria-expanded={open}>
          Manba qatorlari ({formatNumber(count || ids.length)})
        </Button>
        {open && <ObservationLineage datasetId={ref.dataset_id} observationIds={ids} />}
        {open && count > ids.length && (
          <p className={styles.muted}>
            Ro‘yxat {formatNumber(ids.length)} ta qator bilan cheklangan; jami {formatNumber(count)} ta.
          </p>
        )}
      </>
    )
  }
  if (ref.kind === 'price_explanation') return <p className={styles.note}>Asl hisob: narx izohi (5-hudud, omillar tushuntirishi).</p>
  if (ref.kind === 'none') return <p className={styles.note}>Asl manba havolasi yo‘q: bu hisob-kitob natijasi.</p>
  return (
    <p className={styles.note}>
      Asl yozuv: {ref.kind} <code className={styles.code}>{ref.id ?? '–'}</code>
    </p>
  )
}

function Reviews({ caseId, ev, canWrite }: { caseId: string; ev: HypothesisEvaluation; canWrite: boolean }) {
  const review = useReviewEvaluation(caseId)
  const [kind, setKind] = useState<'note' | 'accepted_for_case' | 'disputed' | 'needs_rerun'>('note')
  const [note, setNote] = useState('')
  return (
    <>
      <h4 className={styles.subhead}>Tahlilchi izohlari va qarorlari</h4>
      <p className={styles.note}>Izoh yoki qaror baholash holatini o‘zgartirmaydi; u tarixda saqlanadi.</p>
      {(ev.reviews ?? []).length === 0 ? (
        <p className={styles.muted}>Hali izoh yo‘q.</p>
      ) : (
        <ol className={styles.plain}>
          {(ev.reviews ?? []).map((r) => (
            <li key={r.id} className={styles.text}>
              <strong>{REVIEW_KIND_UZ[r.kind] ?? r.kind}</strong> · {r.created_by.display_name} · {formatDateTime(r.created_at)}
              <br />
              {r.note}
            </li>
          ))}
        </ol>
      )}
      {canWrite && (
        <form
          className={styles.form}
          onSubmit={(e) => {
            e.preventDefault()
            if (!note.trim()) return
            review.mutate({ evaluation_id: ev.evaluation_id, kind, note: note.trim() }, { onSuccess: () => setNote('') })
          }}
        >
          <Select
            label="Yozuv turi"
            options={Object.entries(REVIEW_KIND_UZ).map(([id, label]) => ({ id, label }))}
            selectedKey={kind}
            onSelectionChange={(k) => setKind(String(k) as typeof kind)}
          />
          <TextArea label="Matn" value={note} onChange={setNote} rows={3} isRequired />
          {review.error && (
            <Notice tone="critical" title="Saqlanmadi">
              {problemMessage(review.error)}
            </Notice>
          )}
          <div className={styles.actions}>
            <Button type="submit" size="sm" variant="secondary" isLoading={review.isPending} isDisabled={!note.trim()}>
              Saqlash
            </Button>
          </div>
        </form>
      )}
    </>
  )
}
