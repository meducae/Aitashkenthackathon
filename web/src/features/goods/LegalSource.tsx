/**
 * The legal basis of a registry as the API stores it: the act (number, issuer, adoption date, lex.uz link), its
 * retrieved editions with checksums, and the monitoring requirement it defines with the reference rate in force.
 * Nothing here is typed in by hand: every fact comes from /regulatory/documents, /requirements and /reference-rates.
 */
import { Badge, Disclosure, Link } from '../../design-system/components'
import { formatDate, formatDecimalString } from '../../lib/format'
import { currentVersion, rateOn, REQUIREMENT_STATUS, type DocumentOut, type ReferenceRateOut, type RequirementOut } from './model'
import styles from './GoodsPage.module.css'

const AMENDMENT_KEYS: Record<string, string> = { published_on: 'Nashr sanasi', registry_ref: 'Rasmiy manba' }
// The act's kind as the API stores it (reg.documents.doc_type), in words; an unknown kind is shown as stored.
const DOC_TYPES: Record<string, string> = {
  presidential_resolution: 'qaror',
  cabinet_resolution: 'qaror',
  presidential_decree: 'farmon',
  law: 'qonun',
}

function amendmentText(a: Record<string, string>): string {
  return Object.entries(a)
    .map(([k, v]) => (k === 'published_on' ? formatDate(v) : `${AMENDMENT_KEYS[k] ? '' : `${k}: `}${v}`))
    .join(' · ')
}

export function DocumentCard({ doc }: { doc: DocumentOut }) {
  const current = currentVersion(doc)
  return (
    <section className={styles.card} aria-labelledby={`doc-${doc.slug}`}>
      <p className={styles.eyebrow}>Huquqiy asos</p>
      <h3 id={`doc-${doc.slug}`} className={styles.cardTitle}>
        {doc.title}
      </h3>
      <p className={styles.muted}>
        {doc.issuer} · {DOC_TYPES[doc.doc_type] ?? doc.doc_type} № {doc.number} · {formatDate(doc.adopted_on)}
      </p>
      <dl className={styles.facts}>
        <div>
          <dt>Amaldagi tahrir</dt>
          <dd>{current?.edition_date ? formatDate(current.edition_date) : 'Sanasi ko‘rsatilmagan'}</dd>
        </div>
        {current && (
          <div>
            <dt>Matn olingan</dt>
            <dd>{formatDate(current.retrieved_at)}</dd>
          </div>
        )}
        {current && (
          <div>
            <dt>SHA-256</dt>
            <dd>
              <code title={current.sha256}>
                {current.sha256.slice(0, 12)}…
              </code>
            </dd>
          </div>
        )}
      </dl>
      <p>
        <Link href={doc.url}>Hujjat matni (lex.uz)</Link>
      </p>
      {doc.versions.length > 0 && (
        <Disclosure title={`Saqlangan tahrirlar (${doc.versions.length})`}>
          <ul className={styles.versions}>
            {doc.versions.map((v) => (
              <li key={v.id}>
                <span className={styles.versionHead}>
                  <strong>{v.edition_date ? formatDate(v.edition_date) : 'Sanasiz tahrir'}</strong>
                  <Badge size="sm" tone={v.status === 'current' ? 'primary' : 'neutral'} icon={v.status === 'current' ? 'check' : 'history'}>
                    {v.status === 'current' ? 'Amalda' : 'Eskirgan'}
                  </Badge>
                </span>
                <span className={styles.muted}>
                  Olingan {formatDate(v.retrieved_at)} · <code title={v.sha256}>{v.sha256.slice(0, 12)}…</code> ·{' '}
                  <Link href={v.url}>manba</Link>
                </span>
                {v.amendments.length > 0 && (
                  <span className={styles.muted}>Rasmiy nashrlar: {v.amendments.map(amendmentText).join('; ')}</span>
                )}
              </li>
            ))}
          </ul>
        </Disclosure>
      )}
    </section>
  )
}

const PARAM_LABELS: Record<string, string> = {
  window_days: 'Oyna, kun',
  window_rule: 'Oyna qoidasi',
  comparison: 'Taqqoslash',
  threshold: 'Chegara',
  nizom_point: 'Nizom bandi',
  nizom_title: 'Nizom',
}
/** Parameters shown in their own place (the verbatim definition, the rate) or that only repeat the context. */
const PARAM_HIDDEN = new Set(['definition_verbatim', 'definition_official_uzc', 'threshold_rate_id', 'registry_id', 'wording_note'])

export function RequirementCard({
  requirement,
  rates,
  date,
}: {
  requirement: RequirementOut
  /** Published values of the reference rate the requirement names (`threshold_rate_id`), if any. */
  rates: readonly ReferenceRateOut[] | undefined
  /** ISO date the registry is read on. */
  date: string
}) {
  const status = REQUIREMENT_STATUS[requirement.status]
  const p = requirement.parameters
  const rate = rates ? rateOn(rates, date) : undefined
  const verbatim = typeof p.definition_verbatim === 'string' ? p.definition_verbatim : null
  const shown = Object.entries(p).filter(([k]) => !PARAM_HIDDEN.has(k))
  return (
    <section className={styles.card} aria-labelledby={`req-${requirement.code}`}>
      <p className={styles.eyebrow}>Monitoring talabi · {requirement.clause}</p>
      <h3 id={`req-${requirement.code}`} className={styles.cardTitle}>
        <code>{requirement.code}</code>
      </h3>
      <p>
        <Badge size="sm" tone={status.tone} icon={status.icon}>
          {status.label}
        </Badge>
      </p>
      {/* The criterion itself and its threshold stay in view; the Nizom's full wording and parameters open on request. */}
      {verbatim ? <blockquote className={styles.quote}>{verbatim}</blockquote> : <p className={styles.body}>{requirement.description_uz}</p>}
      {typeof p.threshold_rate_id === 'string' && (
        <div className={styles.rate}>
          <p className={styles.eyebrow}>Chegara qiymati, {formatDate(date)} holatiga</p>
          {rate ? (
            <>
              <p className={styles.rateValue}>{formatDecimalString(rate.value, 2)}% yillik</p>
              <p className={styles.muted}>
                {rate.effective_to
                  ? `${formatDate(rate.effective_from)} – ${formatDate(rate.effective_to)}`
                  : `${formatDate(rate.effective_from)} dan`}{' '}
                · olingan {formatDate(rate.retrieved_at)} · <Link href={rate.source_url}>manba</Link>
              </p>
            </>
          ) : (
            <p className={styles.muted}>
              {rates ? 'Bu sana uchun e’lon qilingan stavka saqlanmagan.' : 'Stavka yuklanmoqda…'} (
              <code>{p.threshold_rate_id}</code>)
            </p>
          )}
        </div>
      )}
      {(verbatim || typeof p.wording_note === 'string' || shown.length > 0) && (
        <Disclosure title="Nizom matni va parametrlar" headingLevel={4}>
          {verbatim && <p className={styles.body}>{requirement.description_uz}</p>}
          {typeof p.wording_note === 'string' && <p className={styles.muted}>{p.wording_note}</p>}
          {shown.length > 0 && (
            <dl className={styles.facts}>
              {shown.map(([k, v]) => (
                <div key={k}>
                  <dt>{PARAM_LABELS[k] ?? k}</dt>
                  <dd>{k === 'threshold' && typeof p.threshold_rate_id === 'string' ? 'Markaziy bank asosiy stavkasi' : String(v)}</dd>
                </div>
              ))}
            </dl>
          )}
        </Disclosure>
      )}
    </section>
  )
}
