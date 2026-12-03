/**
 * One receipt in full: identity, the QR link evidence, lines with the effective unit price after the receipt discount,
 * integrity signals (reasons for review, not findings), the state history, verifications and, with fiscal.review, a
 * decision with its rationale. The merchant appears only as its keyed code.
 */
import { useEffect, useRef, useState } from 'react'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import {
  Badge,
  Button,
  DescriptionList,
  IconButton,
  Link,
  Notice,
  Select,
  Skeleton,
  Table,
  TextArea,
} from '../../design-system/components'
import { formatDateTime, formatDecimalString, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { useReceipt, useReview, type ReceiptDetail } from './api'
import {
  KIND_LABEL,
  REVIEW_DECISIONS,
  SEVERITY_LABEL,
  SEVERITY_TONE,
  SIGNAL_CLASS_LABEL,
  money,
  officialReceiptUrl,
  stateLook,
} from './model'
import { queryState } from './QueryState'
import styles from './FiscalPage.module.css'

export function StateBadge({ state }: { state: string }) {
  const look = stateLook(state)
  return (
    <Badge tone={look.tone} icon={look.icon} size="sm">
      {look.label}
    </Badge>
  )
}

function ReviewForm({ id, manual }: { id: string; manual: boolean }) {
  const [decision, setDecision] = useState<string>('accept')
  const [rationale, setRationale] = useState('')
  const review = useReview(id)
  return (
    <form
      className={styles.stack}
      onSubmit={(e) => {
        e.preventDefault()
        review.mutate(
          { decision: decision as (typeof REVIEW_DECISIONS)[number]['id'], rationale: rationale.trim() },
          { onSuccess: () => setRationale('') },
        )
      }}
    >
      <Select
        label="Qaror"
        description={manual ? 'Qo‘lda kiritilgan chek “Qabul qilish”da ham “Cheklov bilan qabul” bo‘ladi.' : undefined}
        options={REVIEW_DECISIONS}
        selectedKey={decision}
        onSelectionChange={(key) => setDecision(String(key ?? 'accept'))}
      />
      <TextArea
        label="Asos"
        description="Nimani solishtirdingiz, qaysi dalil (kamida 5 belgi)"
        rows={3}
        value={rationale}
        onChange={setRationale}
      />
      {review.isError && (
        <Notice tone="critical" title="Qaror saqlanmadi">
          {problemMessage(review.error)}
        </Notice>
      )}
      <div>
        <Button type="submit" variant="secondary" size="sm" isLoading={review.isPending} isDisabled={rationale.trim().length < 5}>
          Qarorni saqlash
        </Button>
      </div>
    </form>
  )
}

/** A receipt of the synthetic sample (Namuna ma’lumot) is shown read-only: a review decision is for real receipts. */
function Detail({ receipt }: { receipt: ReceiptDetail }) {
  const { can } = useAuth()
  const payments = Object.entries(receipt.payments ?? {}).filter(([, v]) => v !== null)
  const link = officialReceiptUrl(receipt.receipt_link)
  const manual = receipt.verifications.some((v) => String(v.method) === 'manual')
  return (
    <div className={styles.inspectorBody}>
      <div className={styles.badges}>
        <StateBadge state={receipt.reliability_state} />
        <Badge tone="neutral" size="sm">
          {KIND_LABEL[receipt.receipt_kind] ?? receipt.receipt_kind}
        </Badge>
        <DataClassBadge value={receipt.provenance} size="sm" />
      </div>
      <DescriptionList
        layout="columns"
        items={[
          { id: 'time', term: 'Chek vaqti', description: formatDateTime(receipt.purchased_at) },
          { id: 'merchant', term: 'Sotuvchi (kod)', description: <code>{receipt.merchant}</code> },
          { id: 'branch', term: 'Filial', description: receipt.branch ?? '—' },
          { id: 'fm', term: 'FM / chek raqami', description: <code>{`${receipt.terminal_id} / ${receipt.receipt_number}`}</code> },
          { id: 'sign', term: 'Fiskal belgi', description: <code>{receipt.fiscal_sign}</code> },
          { id: 'total', term: 'JAMI', description: money(receipt.total_amount) },
          { id: 'discount', term: 'Chegirma', description: money(receipt.discount_amount) },
          {
            id: 'payments',
            term: 'To‘lovlar',
            description: payments.length ? payments.map(([k, v]) => `${k.replace('_amount', '')}: ${money(v)}`).join(', ') : '—',
          },
          { id: 'link', term: 'Dalil', description: link ? <Link href={link}>rasmiy chek sahifasi</Link> : '—' },
          { id: 'obs', term: 'Yetkazishlar', description: formatNumber(receipt.observation_count) },
        ]}
      />
      <h4 className={styles.inspectorHeading}>Satrlar</h4>
      <Table
        caption="Chek satrlari"
        hideCaption
        layout="stacked"
        rows={receipt.line_details}
        getRowId={(l) => String(l.line_no)}
        columns={[
          { id: 'name', header: 'Nomi', isRowHeader: true, cell: (l) => `${l.line_no}. ${l.product_name}` },
          { id: 'qty', header: 'Miqdor', numeric: true, cell: (l) => `${formatDecimalString(String(l.quantity), 3)} ${l.unit}` },
          { id: 'price', header: 'Narx', numeric: true, cell: (l) => money(l.unit_price) },
          { id: 'eff', header: 'Chegirmadan keyin', numeric: true, cell: (l) => money(l.effective_unit_price) },
          { id: 'mxik', header: 'MXIK', cell: (l) => (l.classification_code ? <code>{l.classification_code}</code> : '—') },
        ]}
      />
      <h4 className={styles.inspectorHeading}>Yaxlitlik signallari</h4>
      {receipt.signals.length === 0 ? (
        <p className={styles.muted}>Signal yo‘q.</p>
      ) : (
        <ul className={styles.list} aria-label="Yaxlitlik signallari (tekshirish sabablari, xulosa emas)">
          {receipt.signals.map((s) => (
            <li key={`${s.rule_id}-${s.reason_code}-${s.created_at}`} className={styles.signal}>
              <Badge tone={SEVERITY_TONE[s.severity] ?? 'neutral'} size="sm">
                {`${s.rule_id} · ${SEVERITY_LABEL[s.severity] ?? s.severity}`}
              </Badge>
              <span>{SIGNAL_CLASS_LABEL[s.signal_class] ?? s.signal_class}</span>
              <code>{s.reason_code}</code>
              {s.resolved_at && <span className={styles.muted}>{`hal bo‘lgan: ${formatDateTime(s.resolved_at)}`}</span>}
            </li>
          ))}
        </ul>
      )}
      <h4 className={styles.inspectorHeading}>Holat tarixi</h4>
      <ol className={styles.list}>
        {receipt.history.map((h, i) => (
          <li key={`${h.at}-${i}`}>
            {`${formatDateTime(h.at)}: ${h.from_state ? `${stateLook(h.from_state).label} → ` : ''}${stateLook(h.to_state).label}`}{' '}
            <code>{h.reason_code}</code>
            {h.rationale && <div className={styles.muted}>{h.rationale}</div>}
          </li>
        ))}
      </ol>
      {receipt.verifications.length > 0 && (
        <>
          <h4 className={styles.inspectorHeading}>Tekshiruvlar</h4>
          <ul className={styles.list}>
            {receipt.verifications.map((v, i) => (
              <li key={i}>
                {String(v.method) === 'manual'
                  ? `Tahlilchi tasdig‘i (organ tekshiruvi emas)${v.attested ? '' : ': tasdiqlanmagan'}`
                  : `${String(v.method)}: ${String(v.result)}${v.authority ? ` (${String(v.authority)})` : ''}`}
                {` · ${formatDateTime(String(v.checked_at))}`}
              </li>
            ))}
          </ul>
        </>
      )}
      {can('fiscal.review') && receipt.provenance !== 'synthetic_evaluation' && (
        <>
          <h4 className={styles.inspectorHeading}>Ishonchlilik qarori</h4>
          <ReviewForm id={receipt.id} manual={manual} />
        </>
      )}
    </div>
  )
}

/**
 * The inspector's content for one receipt. `provenance` is the data class of the selected path: a receipt of the other
 * path (a hand-edited ?chek=) is not shown there, because the two classes are never mixed in one view. `onClose` adds
 * the side panel's head (a drawer has its own); `autoFocus` moves focus to that head when a user opened the receipt.
 * `demo` reads the receipt from the synthetic sample instead of the operational store.
 */
export function ReceiptInspector({
  id,
  provenance,
  demo = false,
  onClose,
  autoFocus = false,
}: {
  id: string
  provenance: string
  demo?: boolean
  onClose?: () => void
  autoFocus?: boolean
}) {
  const receiptQ = useReceipt(id, demo)
  const state = queryState(receiptQ, 'Chek', 'fiscal.read')
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (autoFocus) heading.current?.focus()
  }, [autoFocus])
  const receipt = receiptQ.data
  let body
  if (state) body = state
  else if (receipt === undefined) body = <Skeleton shape="block" height="10rem" />
  else if (receipt === null || String(receipt.provenance) !== provenance) {
    body = (
      <Notice tone="warning" title="Bu chek tanlangan manbaga tegishli emas">
        Har bir manba alohida ma’lumot sinfi va ular bitta ko‘rinishda aralashtirilmaydi. Chekni o‘z manbasida oching.
      </Notice>
    )
  } else body = <Detail receipt={receipt} />
  return (
    <div className={styles.inspectorInner}>
      {onClose && (
        <div className={styles.inspectorHead}>
          <h3 ref={heading} tabIndex={-1} className={styles.inspectorTitle}>
            Chek
          </h3>
          <IconButton label="Inspektorni yopish" icon="close" variant="tertiary" size="sm" onPress={onClose} />
        </div>
      )}
      {body}
    </div>
  )
}
