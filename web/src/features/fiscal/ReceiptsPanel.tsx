/**
 * Receipts of one path (one data class), newest first, and a receipt's detail: identity, the link evidence, lines
 * with the effective unit price after the receipt discount, integrity signals (reasons for review, not findings),
 * the state history and, with fiscal.review, a decision with its rationale. Merchants appear only as keyed codes.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import {
  Badge,
  Button,
  DescriptionList,
  Drawer,
  EmptyState,
  Link,
  Notice,
  Pagination,
  Section,
  SegmentedControl,
  Select,
  Skeleton,
  Table,
  TextArea,
  type TableColumn,
} from '../../design-system/components'
import { formatDateTime, formatDecimalString, formatNumber } from '../../lib/format'
import {
  RECEIPTS_PAGE_SIZE,
  useReceipt,
  useReceipts,
  useReview,
  type ReceiptDetail,
  type ReceiptSummary,
  type SourceId,
} from './api'
import {
  KIND_LABEL,
  REVIEW_DECISIONS,
  SEVERITY_LABEL,
  SEVERITY_TONE,
  SIGNAL_CLASS_LABEL,
  SOURCE_OPTIONS,
  STATE_LOOK,
  officialReceiptUrl,
  stateLook,
} from './model'
import { queryState } from './QueryState'
import styles from './FiscalPage.module.css'

const ALL = 'all'

function money(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${formatDecimalString(String(value), 2)} so‘m`
}

function StateBadge({ state }: { state: string }) {
  const look = stateLook(state)
  return (
    <Badge tone={look.tone} icon={look.icon} size="sm">
      {look.label}
    </Badge>
  )
}

function ReviewForm({ id }: { id: string }) {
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
        options={REVIEW_DECISIONS}
        selectedKey={decision}
        onSelectionChange={(key) => setDecision(String(key ?? 'accept'))}
      />
      <TextArea
        label="Asos"
        description="Qaror nima uchun to‘g‘ri: nimani solishtirdingiz, qaysi dalil (kamida 5 belgi)"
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
        <Button type="submit" variant="secondary" isLoading={review.isPending} isDisabled={rationale.trim().length < 5}>
          Qarorni saqlash
        </Button>
      </div>
    </form>
  )
}

function Detail({ receipt }: { receipt: ReceiptDetail }) {
  const { can } = useAuth()
  const payments = Object.entries(receipt.payments ?? {}).filter(([, v]) => v !== null)
  return (
    <div className={styles.stack}>
      <div className={styles.badges}>
        <StateBadge state={receipt.reliability_state} />
        <Badge tone="neutral" size="sm">
          {KIND_LABEL[receipt.receipt_kind] ?? receipt.receipt_kind}
        </Badge>
        <Badge tone="neutral" size="sm">
          {receipt.provenance}
        </Badge>
      </div>
      <DescriptionList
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
          {
            id: 'link',
            term: 'Dalil',
            description: officialReceiptUrl(receipt.receipt_link) ? (
              <Link href={receipt.receipt_link ?? ''}>rasmiy chek sahifasi</Link>
            ) : (
              '—'
            ),
          },
          { id: 'obs', term: 'Yetkazishlar', description: formatNumber(receipt.observation_count) },
        ]}
      />
      <Section level={4} title="Satrlar">
        <Table
          caption="Chek satrlari"
          hideCaption
          rows={receipt.line_details}
          getRowId={(l) => String(l.line_no)}
          columns={[
            { id: 'no', header: '№', numeric: true, cell: (l) => l.line_no },
            { id: 'name', header: 'Nomi', isRowHeader: true, cell: (l) => l.product_name },
            { id: 'mxik', header: 'MXIK', cell: (l) => (l.classification_code ? <code>{l.classification_code}</code> : '—') },
            { id: 'qty', header: 'Miqdor', numeric: true, cell: (l) => `${formatDecimalString(String(l.quantity), 3)} ${l.unit}` },
            { id: 'price', header: 'Birlik narxi', numeric: true, cell: (l) => money(l.unit_price) },
            { id: 'eff', header: 'Chegirmadan keyin', numeric: true, cell: (l) => money(l.effective_unit_price) },
            { id: 'total', header: 'Summa', numeric: true, cell: (l) => money(l.line_total) },
            { id: 'good', header: 'Reyestr tovari', cell: (l) => l.product_id ?? '—' },
          ]}
        />
      </Section>
      <Section level={4} title="Yaxlitlik signallari" description="Tekshirish uchun sabablar; firibgarlik xulosasi emas.">
        {receipt.signals.length === 0 ? (
          <p className={styles.muted}>Signal yo‘q.</p>
        ) : (
          <ul className={styles.list}>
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
      </Section>
      <Section level={4} title="Holat tarixi">
        <ol className={styles.list}>
          {receipt.history.map((h, i) => (
            <li key={`${h.at}-${i}`}>
              {`${formatDateTime(h.at)}: ${h.from_state ? `${stateLook(h.from_state).label} → ` : ''}${stateLook(h.to_state).label}`}
              {' '}
              <code>{h.reason_code}</code>
              {h.actor && ` · ${h.actor}`}
              {h.rationale && <div className={styles.muted}>{h.rationale}</div>}
            </li>
          ))}
        </ol>
      </Section>
      {receipt.verifications.length > 0 && (
        <Section level={4} title="Tekshiruvlar">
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
        </Section>
      )}
      {can('fiscal.review') && (
        <Section level={4} title="Ishonchlilik qarori">
          <ReviewForm id={receipt.id} />
        </Section>
      )}
    </div>
  )
}

function ReceiptDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const receiptQ = useReceipt(id)
  const state = queryState(receiptQ, 'Chek', 'fiscal.read')
  return (
    <Drawer isOpen onOpenChange={(open) => !open && onClose()} title="Chek" size="lg">
      {state ?? (receiptQ.data ? <Detail receipt={receiptQ.data} /> : <Skeleton shape="block" height="10rem" />)}
    </Drawer>
  )
}

const COLUMNS: TableColumn<ReceiptSummary>[] = [
  { id: 'time', header: 'Vaqt', isRowHeader: true, cell: (r) => formatDateTime(r.purchased_at) },
  { id: 'merchant', header: 'Sotuvchi', cell: (r) => <code>{r.merchant}</code> },
  { id: 'branch', header: 'Filial', cell: (r) => r.branch ?? '—' },
  { id: 'kind', header: 'Turi', cell: (r) => KIND_LABEL[r.receipt_kind] ?? r.receipt_kind },
  { id: 'total', header: 'JAMI', numeric: true, cell: (r) => money(r.total_amount) },
  { id: 'state', header: 'Holat', cell: (r) => <StateBadge state={r.reliability_state} /> },
  { id: 'signals', header: 'Signallar', numeric: true, cell: (r) => formatNumber(r.signal_count) },
]

export function ReceiptsPanel({ openId, onOpen }: { openId: string | null; onOpen: (id: string | null) => void }) {
  const [source, setSource] = useState<SourceId>('soliq_receipt_check')
  const [state, setState] = useState<string | null>(null)
  const [offset, setOffset] = useState(0)
  const receiptsQ = useReceipts(source, state, offset)
  const blocked = queryState(receiptsQ, 'Cheklar', 'fiscal.read')
  const page = receiptsQ.data
  const total = page?.total ?? 0
  const columns: TableColumn<ReceiptSummary>[] = [
    ...COLUMNS,
    {
      id: 'open',
      header: 'Batafsil',
      label: 'Batafsil',
      cell: (r) => (
        <Button size="sm" variant="tertiary" onPress={() => onOpen(r.id)} aria-label={`Chekni ochish: ${formatDateTime(r.purchased_at)}`}>
          Ochish
        </Button>
      ),
    },
  ]
  return (
    <div className={styles.stack}>
      <div className={styles.toolbar}>
        <SegmentedControl
          label="Manba"
          options={SOURCE_OPTIONS}
          value={source}
          onChange={(v) => {
            setSource(v)
            setOffset(0)
          }}
        />
        <Select
          label="Holat"
          options={[{ id: ALL, label: 'Barcha holatlar' }, ...Object.entries(STATE_LOOK).map(([id, l]) => ({ id, label: l.label }))]}
          selectedKey={state ?? ALL}
          onSelectionChange={(key) => {
            setState(key === null || key === ALL ? null : String(key))
            setOffset(0)
          }}
          className={styles.filter}
        />
      </div>
      {blocked ??
        (total === 0 ? (
          <EmptyState
            icon="receipt"
            headingLevel={3}
            title={source === 'soliq_fiscal' ? 'Ruxsat etilgan eksport: kirish kutilmoqda' : 'Hali chek yuborilmagan'}
            description={
              source === 'soliq_fiscal'
                ? 'Soliq bilan ma’lumot almashish kelishuvi yo‘q, shuning uchun eksport import qilinmagan. Bu yerda faqat haqiqatda import qilingan cheklar ko‘rinadi.'
                : 'Tahlilchilar o‘zlaridagi cheklarni “Chek kiritish” bo‘limida yuboradi. Bu namuna, to‘liq qamrov emas.'
            }
          />
        ) : (
          <>
            <Table
              caption="Cheklar"
              hideCaption
              columns={columns}
              rows={page?.items ?? []}
              getRowId={(r) => r.id}
              isRowHighlighted={(r) => r.id === openId}
            />
            <Pagination
              hasPrevious={offset > 0}
              hasNext={offset + RECEIPTS_PAGE_SIZE < total}
              onPrevious={() => setOffset(Math.max(0, offset - RECEIPTS_PAGE_SIZE))}
              onNext={() => setOffset(offset + RECEIPTS_PAGE_SIZE)}
              summary={`${formatNumber(offset + 1)}–${formatNumber(Math.min(offset + RECEIPTS_PAGE_SIZE, total))} / ${formatNumber(total)}`}
            />
          </>
        ))}
      {openId && <ReceiptDrawer id={openId} onClose={() => onOpen(null)} />}
    </div>
  )
}
