/**
 * The evidence inspector of one hypothesis evaluation: why it has its two statuses, every evidence item grouped by
 * its relationship (with dataset, method, period, model and limitations, and its original rows), evidence shared with
 * other hypotheses (never an independent confirmation), what is missing, then the analytical tests, metrics and
 * uncertainty on demand. Lists only, no wide tables: it reads in a 320 px column and a 480 px sticky panel alike.
 */
import { useState, type ReactNode } from 'react'
import { Badge, Button, Notice } from '../../../design-system/components'
import { formatDate, formatNumber } from '../../../lib/format'
import { DataClassBadge } from '../../shared/DataClassBadge'
import styles from '../HypothesesPage.module.css'
import { ObservationLineage } from '../ObservationLineage'
import { RetrospectiveLabel, StatusBadge } from '../parts'
import { methodLabel, methodologyVersion, modelLabel } from '../model'
import { assessmentOf, EVALUATION_STATUS } from '../status'
import { BlockHeading } from './BlockHeading'
import type { EvidenceView, HeadingLevel, InspectorView, Relationship, Scalar } from './types'

export interface EvidenceInspectorBlockProps {
  evaluation: InspectorView
  /** Opens a hypothesis named in the evaluation; plain text when absent. */
  onSelectHypothesis?: (id: string) => void
  /** Opens an item's source rows; by default they open inline through /sources/lineage. */
  onOpenSource?: (datasetId: string, observationIds: readonly string[]) => void
  /** The host's own controls (review notes, the counterfactual lab), after the evidence. */
  footer?: ReactNode
  headingLevel?: HeadingLevel
}

const OUTCOME_UZ: Record<string, string> = {
  supports: 'qo‘llab-quvvatlaydi',
  consistent: 'zid emas',
  contradicts: 'zid',
  inconclusive: 'xulosa yo‘q',
  not_run: 'bajarilmadi',
}

const GROUP_UZ: Record<Relationship, string> = {
  SUPPORTS: 'Qo‘llab-quvvatlovchi',
  CONTRADICTS: 'Zid',
  CONSISTENT: 'Zid bo‘lmagan',
  UNRESOLVED: 'Hal qilinmagan',
}

const ORDER: Relationship[] = ['SUPPORTS', 'CONTRADICTS', 'CONSISTENT', 'UNRESOLVED']

const value = (v: Scalar) => (typeof v === 'number' ? formatNumber(v, 4) : v === null ? '–' : String(v))

/** One level under the block's own heading. */
function Sub({ level, children }: { level?: HeadingLevel; children: ReactNode }) {
  return level === 2 ? <h3 className={styles.subhead}>{children}</h3> : <h4 className={styles.subhead}>{children}</h4>
}

function HypothesisRef({ id, onSelect }: { id: string; onSelect?: (id: string) => void }) {
  if (!onSelect) return <code className={styles.code}>{id}</code>
  return (
    <button type="button" className={styles.chip} onClick={() => onSelect(id)}>
      {id}
    </button>
  )
}

export function EvidenceInspectorBlock({ evaluation: ev, onSelectHypothesis, onOpenSource, footer, headingLevel }: EvidenceInspectorBlockProps) {
  const status = EVALUATION_STATUS[ev.status]
  const assessment = assessmentOf(ev.status, ev.assessment)
  const p = ev.provenance
  return (
    <div className={`${styles.block} ${styles.inspector}`}>
      <BlockHeading level={headingLevel}>
        {ev.title} {ev.version && <span className={styles.muted}>v{ev.version}</span>}
      </BlockHeading>
      <div className={styles.statusStack}>
        <div>
          <StatusBadge p={status} />
          <span className={styles.muted}> {status.meaning}</span>
        </div>
        <div>
          <StatusBadge p={assessment} />
          <span className={styles.muted}> {assessment.meaning}</span>
        </div>
      </div>
      {ev.dataClass && (
        <p className={styles.inline}>
          <DataClassBadge value={ev.dataClass} size="sm" />
        </p>
      )}
      {ev.retrospectiveReasons && <RetrospectiveLabel reasons={ev.retrospectiveReasons} />}
      <p className={styles.text}>{ev.reason}</p>
      {(ev.gatedBy ?? []).length > 0 && (
        <Notice tone="warning" title="Boshqa gipoteza natijasi to‘xtatdi">
          <span className={styles.inline}>
            {(ev.gatedBy ?? []).map((h) => (
              <HypothesisRef key={h} id={h} onSelect={onSelectHypothesis} />
            ))}
            — ma’lumot yaxlitligi yoki mahsulot mosligi hal bo‘lmaguncha baholanmaydi.
          </span>
        </Notice>
      )}

      {ORDER.map((group) => {
        const items = ev.evidence.filter((e) => e.relationship === group)
        if (items.length === 0) return null
        return (
          <section key={group} aria-label={`${GROUP_UZ[group]} dalillar`} className={styles.stack}>
            <Sub level={headingLevel}>
              {GROUP_UZ[group]} dalillar ({formatNumber(items.length)})
            </Sub>
            {items.map((e) => (
              <EvidenceCard key={e.id} e={e} onSelectHypothesis={onSelectHypothesis} onOpenSource={onOpenSource} />
            ))}
          </section>
        )
      })}

      {ev.missing.length > 0 && (
        <section aria-label="Yetishmayotgan ma’lumot" className={styles.stack}>
          <Sub level={headingLevel}>Yetishmayotgan ma’lumot</Sub>
          <p className={styles.note}>Yetishmayotgan ma’lumot gipotezaga qarshi dalil emas.</p>
          <ul className={styles.plain}>
            {ev.missing.map((m) => (
              <li key={m.id} className={styles.text}>
                {m.label}
                {m.availability && <span className={styles.muted}> · {m.availability}</span>}
                {m.detail && <span className={styles.muted}> — {m.detail}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {(ev.competing ?? []).length > 0 && (
        <p className={styles.inline}>
          <span className={styles.muted}>Raqobatdosh tushuntirishlar:</span>
          {(ev.competing ?? []).map((h) => (
            <HypothesisRef key={h} id={h} onSelect={onSelectHypothesis} />
          ))}
        </p>
      )}

      {ev.tests.length > 0 && (
        <details>
          <summary className={styles.muted}>Analitik testlar ({formatNumber(ev.tests.length)})</summary>
          <ul className={styles.plain}>
            {ev.tests.map((t) => (
              <li key={t.id} className={styles.item}>
                <p className={styles.itemTitle}>
                  {t.label} <span className={styles.muted}>· {OUTCOME_UZ[t.outcome] ?? t.outcome}</span>
                </p>
                <p className={styles.text}>{t.reason}</p>
                {t.method && (
                  <p className={styles.note} title={t.method}>
                    Usul: {methodLabel(t.method)}
                  </p>
                )}
                {t.statistics && Object.keys(t.statistics).length > 0 && (
                  <p className={styles.note}>
                    {Object.entries(t.statistics)
                      .map(([k, v]) => `${k} = ${value(v)}`)
                      .join(' · ')}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}

      {(ev.metrics ?? []).length > 0 && (
        <details>
          <summary className={styles.muted}>Hisoblangan ko‘rsatkichlar ({formatNumber((ev.metrics ?? []).length)})</summary>
          <ul className={styles.plain}>
            {(ev.metrics ?? []).map((m) => (
              <li key={m.id} className={styles.text}>
                {m.label}: <strong className={styles.figure}>{value(m.value)}</strong>
                {m.unit ? ` ${m.unit}` : ''}
                {m.interval
                  ? ` (${m.interval.level != null ? `${formatNumber(m.interval.level * 100)} % ` : ''}oraliq ${formatNumber(m.interval.low, 4)} … ${formatNumber(m.interval.high, 4)})`
                  : ''}
                {m.evidenceId && <span className={styles.muted}> · dalil {m.evidenceId.slice(0, 8)}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}

      {((ev.uncertainty ?? []).length > 0 || (ev.confounders ?? []).length > 0 || ev.limitations.length > 0) && (
        <details>
          <summary className={styles.muted}>Noaniqlik va cheklovlar</summary>
          <ul className={styles.list}>
            {(ev.uncertainty ?? []).map((u, i) => (
              <li key={`u:${i}`}>
                {u.label}
                {u.low != null && u.high != null ? `: ${formatNumber(u.low, 2)} … ${formatNumber(u.high, 2)}${u.unit ? ` ${u.unit}` : ''}` : ''}
                {u.level != null ? ` (${formatNumber(u.level * 100)} %)` : ''}
                {u.note ? <span className={styles.muted}> · {u.note}</span> : null}
              </li>
            ))}
            {(ev.confounders ?? []).map((c) => (
              <li key={`c:${c}`}>Chalg‘ituvchi omil: {c}</li>
            ))}
            {ev.limitations.map((c) => (
              <li key={`l:${c}`}>{c}</li>
            ))}
          </ul>
        </details>
      )}

      {(ev.applicability || p) && (
        <p className={styles.note}>
          {ev.applicability ? `Qo‘llanilishi: ${ev.applicability}. ` : ''}
          {p?.method ? (
            <>
              Usul: <span title={p.method}>{methodLabel(p.method)}</span>
            </>
          ) : null}
          {p?.methodology ? ` · metodika ${methodologyVersion(p.methodology)}` : ''}
          {p?.asOf ? ` · holat sanasi ${formatDate(p.asOf)}` : ''}
          {p?.observations != null ? ` · ${formatNumber(p.observations)} ta manba kuzatuvi` : ''}
          {p?.sha256 ? (
            <>
              {' '}
              · sha256 <code className={styles.code}>{p.sha256.slice(0, 12)}</code>
            </>
          ) : null}
        </p>
      )}
      {footer}
    </div>
  )
}

function EvidenceCard({
  e,
  onSelectHypothesis,
  onOpenSource,
}: {
  e: EvidenceView
  onSelectHypothesis?: (id: string) => void
  onOpenSource?: (datasetId: string, observationIds: readonly string[]) => void
}) {
  const [open, setOpen] = useState(false)
  if (e.title === null) {
    return (
      <div className={styles.item}>
        <p className={styles.muted}>Dalil {e.id.slice(0, 8)} bu ishga tushirishning dalil grafigida topilmadi.</p>
      </div>
    )
  }
  const values = Object.entries(e.values)
  const src = e.source
  return (
    <div className={styles.item}>
      <p className={styles.itemTitle}>{e.title}</p>
      <p className={styles.inline}>
        {e.relationLabel && (
          <Badge size="sm" tone="neutral">
            {e.relationLabel}
          </Badge>
        )}
        {e.epistemic && (
          <Badge size="sm" tone="neutral">
            {e.epistemic}
          </Badge>
        )}
        {e.dataClass && <DataClassBadge value={e.dataClass} size="sm" />}
        {!e.independent && (
          <Badge size="sm" tone="warning" icon="layer">
            Mustaqil emas
          </Badge>
        )}
      </p>
      {e.sharedWith.length > 0 && (
        <p className={styles.inline}>
          <span className={styles.muted}>Yana sanaladi:</span>
          {e.sharedWith.map((h) => (
            <HypothesisRef key={h} id={h} onSelect={onSelectHypothesis} />
          ))}
          <span className={styles.muted}>— bitta dalil, mustaqil tasdiq emas.</span>
        </p>
      )}
      {values.length > 0 && (
        <dl className={styles.values}>
          {values.map(([k, v]) => (
            <div key={k}>
              <dt>
                <code className={styles.code}>{k}</code>
              </dt>
              <dd className={styles.figure}>
                {value(v)}
                {e.units?.[k] ? ` ${e.units[k]}` : ''}
              </dd>
            </div>
          ))}
        </dl>
      )}
      <p className={styles.note}>
        {e.datasetId ? (
          <>
            <code className={styles.code}>{e.datasetId}</code>
            {e.snapshotId ? ` · snapshot ${e.snapshotId.slice(0, 8)}` : ''}
            {' · '}
          </>
        ) : null}
        {e.period ? `${formatDate(e.period.start)} – ${formatDate(e.period.end)} · ` : ''}
        {e.method ? <span title={e.method}>usul: {methodLabel(e.method)} · </span> : ''}
        {e.model ? <span title={e.model}>{modelLabel(e.model)} · </span> : ''}
        {e.sha256 ? (
          <>
            sha256 <code className={styles.code}>{e.sha256.slice(0, 12)}</code>
          </>
        ) : null}
      </p>
      {e.limitations.length > 0 && (
        <ul className={styles.list}>
          {e.limitations.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      )}
      {src ? (
        onOpenSource ? (
          <Button size="sm" variant="tertiary" iconStart="external" onPress={() => onOpenSource(src.datasetId, src.observationIds)}>
            Manba qatorlari ({formatNumber(src.total || src.observationIds.length)})
          </Button>
        ) : (
          <>
            <Button size="sm" variant="tertiary" iconStart={open ? 'chevron-up' : 'chevron-down'} onPress={() => setOpen((o) => !o)} aria-expanded={open}>
              Manba qatorlari ({formatNumber(src.total || src.observationIds.length)})
            </Button>
            {open && <ObservationLineage datasetId={src.datasetId} observationIds={src.observationIds} />}
            {open && src.total > src.observationIds.length && (
              <p className={styles.muted}>
                Ro‘yxat {formatNumber(src.observationIds.length)} ta qator bilan cheklangan; jami {formatNumber(src.total)} ta.
              </p>
            )}
          </>
        )
      ) : (
        e.originNote && <p className={styles.note}>{e.originNote}</p>
      )}
    </div>
  )
}
