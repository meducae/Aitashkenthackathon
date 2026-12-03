/**
 * Region 1, the event as the workspace's top strip: what moved, by how much, when, the data class and quality, and the
 * run's state in one dense band; whose prices, where, under which registry, from which source and how completely
 * observed open on demand. Every value is the MarketEvent as the API normalized it.
 */
import { Badge, Link } from '../../design-system/components'
import { formatDate, formatDecimalString, formatNumber, formatPercent } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import type { CaseRef } from './api'
import { DatasetName } from './parts'
import type { HypothesisRunSummary, MarketEvent } from '../../api/generated/contracts'
import {
  calendarLabel,
  CASE_STATUS_UZ,
  ENTRY_STATUS_UZ,
  eventContextLinks,
  EVENT_TYPE_UZ,
  MARKET_TYPE_UZ,
  ORIGIN_UZ,
  OWNER_VERIFICATION_UZ,
  PRICE_CLASS_UZ,
  QUALITY_UZ,
  methodologyVersion,
  shortId,
} from './model'
import styles from './HypothesesPage.module.css'

const REGISTRY_UZ: Record<string, string> = {
  exchange_listed: 'A ro‘yxat (birjada sotiladigan)',
  essential_goods: 'B ro‘yxat (zarur tovarlar)',
}

const price = (v: string) => formatDecimalString(v, 2)

export function EventSummary({ event, caseRef, run }: { event: MarketEvent; caseRef: CaseRef; run: HypothesisRunSummary | null }) {
  const cov = event.observation_coverage
  const quality = QUALITY_UZ[event.data_quality_status]
  const spec = typeof event.product_specification['spec_label'] === 'string' ? event.product_specification['spec_label'] : null
  // A rise or a fall in the market's up/down colours (the sign stays in the text; colour is never the only cue).
  const direction = event.percentage_change > 0 ? 'up' : event.percentage_change < 0 ? 'down' : undefined
  const links = eventContextLinks(event)
  return (
    <section id="hodisa" aria-labelledby="hodisa-h" className={styles.summary}>
      <div className={styles.strip}>
        <h2 id="hodisa-h" className={styles.stripTitle}>
          <Badge size="sm" tone="neutral" icon="pulse">
            {EVENT_TYPE_UZ[event.event_type]}
          </Badge>
          <span>{event.product_label}</span>
        </h2>
        <span className={styles.stripFigure} data-direction={direction}>
          {formatPercent(event.percentage_change, 2)}
        </span>
        <span className={styles.muted}>
          {formatDate(event.observation_start)} – {formatDate(event.observation_end)} · {formatNumber(event.duration_days)} kun
        </span>
        <DataClassBadge value={event.data_origin} size="sm" />
        <Badge size="sm" tone={quality.tone} icon={quality.tone === 'critical' ? 'critical' : quality.tone === 'warning' ? 'warning' : quality.tone === 'success' ? 'check-circle' : 'minus'}>
          {quality.label}
        </Badge>
        <span className={styles.muted}>
          {run ? `${run.retrospective ? 'retrospektiv holat sanasi' : 'holat sanasi'} ${formatDate(run.as_of)}` : 'hali baholanmagan'}
        </span>
        {/* The event's own context, onward (directive 14 §9): its series, its price explanation, the AI analyst. */}
        {links.series && <Link href={links.series}>Narx qatori</Link>}
        {links.explanation && <Link href={links.explanation}>Narx izohi</Link>}
        {links.analyst && <Link href={links.analyst}>AI tahlilchidan so‘rash</Link>}
      </div>
      <details className={styles.stripDetails}>
        <summary className={styles.muted}>Hodisa tafsilotlari</summary>
      <dl className={styles.facts}>
        <div>
          <dt>Mahsulot</dt>
          <dd>
            {event.product_label}
            {spec ? ` · ${spec}` : ''}
          </dd>
        </div>
        <div>
          <dt>Sotuvchi yoki guruh</dt>
          <dd>
            {event.enterprise_labels.length ? event.enterprise_labels.join(', ') : 'Bozor qatori (korxona emas)'}
            <span className={styles.muted}> · {OWNER_VERIFICATION_UZ[event.owner_verification]}</span>
          </dd>
        </div>
        <div>
          <dt>Geografik bozor</dt>
          <dd>{event.geographic_market.definition_uz}</dd>
        </div>
        <div>
          <dt>Boshlanish · davomiylik</dt>
          <dd>
            {formatDate(event.observation_start)} – {formatDate(event.observation_end)} · {formatNumber(event.duration_days)} kun
          </dd>
        </div>
        <div>
          <dt>Kuzatilgan o‘zgarish</dt>
          <dd>
            <span className={styles.figure} data-direction={direction}>
              {formatPercent(event.percentage_change, 2)}
            </span>
            <span className={styles.muted}>
              {' '}
              {price(event.price_before)} → {price(event.price_after)} {event.price_unit_label} ({event.absolute_change.startsWith('-') || Number(event.absolute_change) === 0 ? '' : '+'}
              {price(event.absolute_change)})
            </span>
          </dd>
        </div>
        <div>
          <dt>Narx turi</dt>
          <dd>
            {PRICE_CLASS_UZ[event.price_class]} · {MARKET_TYPE_UZ[event.market_type]} · <code className={styles.code}>{event.price_type}</code>
          </dd>
        </div>
        <div>
          <dt>Asos davri</dt>
          <dd>
            {formatDate(event.baseline_period.start)} – {formatDate(event.baseline_period.end)}
            <span className={styles.muted}> · {event.baseline_period.definition_uz}</span>
          </dd>
        </div>
        <div>
          <dt>Tartibga solish reyestri</dt>
          <dd>
            {event.regulatory_entries.length === 0
              ? 'Reyestrda yo‘q'
              : event.regulatory_entries.map((r) => (
                  <span key={`${r.registry_id}:${r.entry_id}`} className={styles.inline}>
                    {REGISTRY_UZ[r.registry_id] ?? r.registry_id}: {r.position} · {r.official_name}
                    <span className={styles.muted} title={r.entry_status}>
                      ({ENTRY_STATUS_UZ[r.entry_status] ?? 'holati ko‘rsatilmagan'})
                    </span>
                  </span>
                ))}
          </dd>
        </div>
        <div>
          <dt>Ma’lumot manbasi</dt>
          <dd>
            {event.source_dataset_versions.map((d) => (
              <span key={d.dataset_id} className={styles.inline}>
                <DatasetName id={d.dataset_id} />
                <DataClassBadge value={d.data_class} size="sm" />
              </span>
            ))}
            <span className={styles.muted}>
              {ORIGIN_UZ[event.source.origin]}
              {event.detector_version ? ` · detektor ${methodologyVersion(event.detector_version)}` : ''} · snapshot {shortId(event.snapshot_id)}
            </span>
          </dd>
        </div>
        <div>
          <dt>Kuzatuv qamrovi</dt>
          <dd>
            {formatNumber(cov.observed)} ta kuzatuv
            {cov.expected != null ? ` / ${formatNumber(cov.expected)} kutilgan` : ''}
            {cov.missing != null && cov.missing > 0 ? ` · ${formatNumber(cov.missing)} ta yo‘q` : ''}
            {cov.calendar_basis ? (
              <span className={styles.muted} title={cov.calendar_basis}>
                {' '}
                · {calendarLabel(cov.calendar_basis)}
              </span>
            ) : null}
            {(cov.gaps ?? []).length > 0 && (
              <span className={styles.muted}>
                {' '}
                · uzilishlar: {(cov.gaps ?? []).map((g) => `${formatDate(g.start)}–${formatDate(g.end)}`).join(', ')}
              </span>
            )}
          </dd>
        </div>
        <div>
          <dt>Tekshiruv holati</dt>
          <dd>
            {CASE_STATUS_UZ[caseRef.status]} <span className={styles.muted}>· {caseRef.number}</span>
          </dd>
        </div>
        <div>
          <dt>Baholash</dt>
          <dd>
            {run ? (
              <>
                {formatDate(run.created_at)} · {run.retrospective ? 'retrospektiv holat sanasi (real vaqt emas)' : 'holat sanasi'} {formatDate(run.as_of)}
                <span className={styles.muted}> · metodika {methodologyVersion(run.methodology_version)}</span>
              </>
            ) : (
              'Hali baholanmagan'
            )}
          </dd>
        </div>
      </dl>
      {event.data_quality_notes.length > 0 && (
        <ul className={styles.list} aria-label="Ma’lumot sifati izohlari">
          {event.data_quality_notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
      </details>
    </section>
  )
}
