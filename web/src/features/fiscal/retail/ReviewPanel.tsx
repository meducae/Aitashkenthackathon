/**
 * Product identity on /chakana. For authorized exports: the live review queue (PostgreSQL), each unresolved source
 * product with its verbatim name, identifiers, why it is unresolved and its open proposals; a reviewer with
 * "entities.review" confirms or rejects with a reason, or links a catalogue product by hand. Precision is measured on
 * the reviewed links only. For the demo: the snapshot's links and precision, read-only (decisions are synthetic).
 */
import { useState } from 'react'
import { problemMessage } from '../../../api/client'
import { useAuth } from '../../../app/auth'
import { Badge, Button, Notice, Select, Skeleton, TextField } from '../../../design-system/components'
import { formatNumber, formatPercent } from '../../../lib/format'
import { queryState } from '../QueryState'
import {
  DEMO_DATASET,
  type IdentityLink,
  type Precision,
  type RetailDataset,
  type ReviewItem,
  useCatalogue,
  useDecide,
  useManualLink,
  usePrecision,
  useRetailResult,
  useReviewQueue,
  useRuns,
} from './api'
import { METHOD, RELATION, tableOf } from './model'
import { RetailTable } from './RetailTable'
import styles from './RetailPage.module.css'

const MIN_REASON = 3

function evidenceText(link: IdentityLink): string {
  const e = link.evidence
  const parts: string[] = []
  if (Array.isArray(e.terms) && e.terms.length) parts.push(`atamalar: ${e.terms.join(', ')}`)
  if (e.package_quantity) parts.push(`qadoq: ${String(e.package_quantity)} ${String(e.package_unit ?? '')}`.trim())
  if (Array.isArray(e.package_conflict_with) && e.package_conflict_with.length) {
    parts.push(`shu GTIN boshqa qadoq bilan: ${e.package_conflict_with.length} ta mahsulot`)
  }
  if (link.score !== null) parts.push(`o‘xshashlik ${formatNumber(link.score, 3)}`)
  return parts.join(' · ')
}

function ReviewCard({ item, canDecide }: { item: ReviewItem; canDecide: boolean }) {
  const p = item.product
  const [reason, setReason] = useState('')
  const [productId, setProductId] = useState<string | null>(null)
  const decide = useDecide()
  const manual = useManualLink()
  const catalogue = useCatalogue(canDecide && p.norm_unit !== null)
  const ready = reason.trim().length >= MIN_REASON
  const failure = decide.error ?? manual.error
  return (
    <li className={styles.reviewCard}>
      <div className={styles.reviewHead}>
        <span className={styles.reviewName} lang={p.name_script === 'cyrillic' ? 'ru' : 'uz'}>
          {p.product_name}
        </span>
        <Badge tone="neutral" size="sm">
          {p.retailer_id} · SKU {p.source_sku}
        </Badge>
        {p.gtin && (
          <Badge tone={p.gtin_status === 'valid' ? 'info' : 'warning'} size="sm">
            {`GTIN ${p.gtin}${p.gtin_status === 'valid' ? '' : ` (${p.gtin_status})`}`}
          </Badge>
        )}
        {p.norm_unit && (
          <Badge tone="neutral" size="sm">{`qadoq ${p.package_quantity ?? ''} ${p.package_unit ?? ''}`.trim()}</Badge>
        )}
      </div>
      <p className={styles.reviewWhy}>{item.why_uz}</p>
      {item.candidates.length > 0 ? (
        <ul className={styles.candidates} aria-label="Nomzodlar">
          {item.candidates.map((c) => (
            <li key={c.id} className={styles.candidate}>
              <span>
                <strong>{RELATION[c.relation] ?? c.relation}</strong>
                {` → ${c.product_id ?? c.target_id} · ${METHOD[c.method] ?? c.method}`}
                <span className={styles.muted}>{evidenceText(c) ? ` · ${evidenceText(c)}` : ''}</span>
              </span>
              {canDecide && (
                <span className={styles.candidateActions}>
                  <Button
                    size="sm"
                    variant="primary"
                    isDisabled={!ready}
                    isLoading={decide.isPending && decide.variables?.id === c.id}
                    onPress={() => decide.mutate({ id: c.id, decision: 'confirm', reason: reason.trim() })}
                  >
                    Tasdiqlash
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    isDisabled={!ready}
                    onPress={() => decide.mutate({ id: c.id, decision: 'reject', reason: reason.trim() })}
                  >
                    Rad etish
                  </Button>
                </span>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className={styles.muted}>Nomzod yo‘q: taxmin qilinmaydi.</p>
      )}
      {canDecide && (
        <div className={styles.reviewForm}>
          <TextField
            label="Sabab"
            description="Qaror auditga sabab bilan yoziladi."
            value={reason}
            onChange={setReason}
            className={styles.reasonField}
          />
          {p.norm_unit !== null && catalogue.data && (
            <div className={styles.manual}>
              <Select
                label="Katalog tovari (qo‘lda)"
                placeholder="Tanlang"
                options={catalogue.data.map((g) => ({ id: g.product_id, label: `${g.uz} (${g.product_id})` }))}
                selectedKey={productId}
                onSelectionChange={(k) => setProductId(k === null ? null : String(k))}
              />
              <Button
                variant="secondary"
                isDisabled={!ready || productId === null}
                isLoading={manual.isPending}
                onPress={() =>
                  productId && manual.mutate({ source_product_id: p.id, product_id: productId, reason: reason.trim() })
                }
              >
                Bog‘lash
              </Button>
            </div>
          )}
        </div>
      )}
      {failure && (
        <Notice tone="critical" title="Qaror saqlanmadi">
          {problemMessage(failure)}
        </Notice>
      )}
    </li>
  )
}

function PrecisionTable({ precision }: { precision: Precision }) {
  return (
    <div className={styles.stack}>
      <h3 className={styles.subTitle}>Ko‘rib chiqilgan namunadagi aniqlik</h3>
      <dl className={styles.precision}>
        {precision.methods.map((m) => (
          <div key={m.method} className={styles.precisionItem}>
            <dt>{METHOD[m.method] ?? m.method}</dt>
            <dd>
              {m.precision === null
                ? 'ko‘rib chiqilmagan'
                : `${formatPercent(m.precision * 100, 0, false)} (${m.confirmed}/${m.reviewed}; 95%: ${formatPercent((m.ci_low ?? 0) * 100, 0, false)}–${formatPercent((m.ci_high ?? 0) * 100, 0, false)})`}
            </dd>
          </div>
        ))}
      </dl>
      <p className={styles.muted}>{precision.note_uz}</p>
    </div>
  )
}

function LiveReview() {
  const { can } = useAuth()
  const canDecide = can('entities.review')
  const queueQ = useReviewQueue(true)
  const precisionQ = usePrecision(true)
  const blocked = queryState(queueQ, 'Ko‘rib chiqish navbati', 'market.read')
  if (blocked) return blocked
  const queue = queueQ.data
  if (!queue) return null
  return (
    <div className={styles.stack}>
      <p className={styles.lead}>{queue.note_uz}</p>
      {!canDecide && (
        <p className={styles.muted}>Qaror qabul qilish uchun “entities.review” huquqi kerak; navbat faqat ko‘rinadi.</p>
      )}
      {queue.items.length ? (
        <ul className={styles.reviewList} aria-label={`Aniqlanmagan mahsulotlar: ${queue.total}`}>
          {queue.items.map((item) => (
            <ReviewCard key={item.product.id} item={item} canDecide={canDecide} />
          ))}
        </ul>
      ) : (
        <p className={styles.muted}>Aniqlanmagan mahsulot yo‘q.</p>
      )}
      {precisionQ.data && <PrecisionTable precision={precisionQ.data} />}
    </div>
  )
}

function SnapshotIdentity({ dataset }: { dataset: RetailDataset }) {
  const q = useRetailResult('identity', { dataset_id: dataset })
  const links = tableOf(q.data, 'links')
  const precision = tableOf(q.data, 'precision')
  return (
    queryState(q, 'Identifikatsiya', 'market.read') ?? (
      <div className={styles.stack}>
        <p className={styles.lead}>
          Namuna: bog‘lanishlar va ularning sintetik ko‘rib chiqilishi. Avval GTIN (tekshiruv raqami bilan), keyin nom,
          qadoq va birlik qoidasi; noaniq moslik ko‘rib chiqishda qoladi va narx qatoriga kirmaydi.
        </p>
        {links && <RetailTable table={links} hide={['link_id', 'source_product_id', 'evidence', 'target_kind']} />}
        {precision && (
          <>
            <h3 className={styles.subTitle}>Ko‘rib chiqilgan namunadagi aniqlik</h3>
            <RetailTable table={precision} />
          </>
        )}
      </div>
    )
  )
}

/**
 * Authorized exports: the live queue. While the snapshot still holds only the sample, the live queue is shown as soon
 * as an export has been uploaded (its links are decided before the next snapshot), and the sample's read-only links
 * only while nothing has been uploaded.
 */
export function IdentitySection({ dataset }: { dataset: RetailDataset }) {
  const demo = dataset === DEMO_DATASET
  const runsQ = useRuns(demo)
  if (!demo) return <LiveReview />
  if (runsQ.isPending) return <Skeleton shape="block" height="8rem" />
  if (runsQ.data?.items.length) {
    return (
      <div className={styles.stack}>
        <Notice tone="info" title="Yuklangan eksportlar (jonli navbat)">
          Tahlil hali namunada: yuklangan eksportlar keyingi snapshotda unga almashadi. Quyidagi navbat — yuklangan
          eksportlarning haqiqiy mahsulotlari, namuna emas.
        </Notice>
        <LiveReview />
      </div>
    )
  }
  return <SnapshotIdentity dataset={dataset} />
}
