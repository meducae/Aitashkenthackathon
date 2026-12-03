/**
 * Tekshiruvlar (/tekshiruvlar): the investigation queue. Ordered by the server (open cases first, then priority, then
 * the latest change); filters live in the URL. A user sees the cases they belong to, reviewers and auditors see all.
 */
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import {
  Badge,
  ChoiceChips,
  DemoBadge,
  EmptyState,
  ErrorState,
  Link,
  PageHeader,
  Pagination,
  PermissionDenied,
  Skeleton,
  Switch,
  Table,
  TextField,
  type TableColumn,
} from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { isForbidden, useCaseQueue } from './api'
import { CreateInvestigationButton } from './CreateInvestigationButton'
import {
  DEMO_CASE_DESCRIPTION,
  PAGE_SIZE,
  PRIORITIES,
  PRIORITY,
  STATUS,
  STATUSES,
  parseQueue,
  queueParams,
  queueQuery,
  type QueueFilters,
} from './model'
import styles from './CasesPage.module.css'
import type { CaseSummary } from './types'

const COLUMNS: TableColumn<CaseSummary>[] = [
  {
    id: 'number',
    header: 'Raqam',
    isRowHeader: true,
    cell: (c) => (
      <Link href={`/tekshiruvlar/${c.id}`} variant="standalone">
        {c.number}
      </Link>
    ),
  },
  {
    id: 'title',
    header: 'Nomi',
    cell: (c) => (
      <span className={styles.title}>
        {c.title}
        {c.demo && <DemoBadge className={styles.demo} description={DEMO_CASE_DESCRIPTION} />}
      </span>
    ),
  },
  {
    id: 'priority',
    header: 'Ustuvorlik',
    cell: (c) => (
      <Badge tone={PRIORITY[c.priority].tone} icon={PRIORITY[c.priority].icon} size="sm">
        {PRIORITY[c.priority].label}
      </Badge>
    ),
  },
  {
    id: 'status',
    header: 'Holat',
    cell: (c) => (
      <Badge tone={STATUS[c.status].tone} icon={STATUS[c.status].icon} size="sm">
        {STATUS[c.status].label}
      </Badge>
    ),
  },
  { id: 'lead', header: 'Mas’ul', cell: (c) => c.lead?.display_name ?? '—' },
  { id: 'signals', header: 'Signallar', numeric: true, cell: (c) => formatNumber(c.signal_count) },
  { id: 'evidence', header: 'Dalillar', numeric: true, cell: (c) => formatNumber(c.evidence_count) },
  { id: 'updated', header: 'Oxirgi o‘zgarish', cell: (c) => formatDateTime(c.updated_at) },
]

const STATUS_CHIPS = [
  { id: 'active', label: 'Faol' },
  ...STATUSES.map((s) => ({ id: s, label: STATUS[s].label })),
  { id: 'all', label: 'Barchasi' },
]
const PRIORITY_CHIPS = [{ id: 'any', label: 'Har qanday' }, ...PRIORITIES.map((p) => ({ id: p, label: PRIORITY[p].label }))]

export default function CasesPage() {
  const { can } = useAuth()
  const [params, setParams] = useSearchParams()
  const filters = parseQueue(params)
  const [search, setSearch] = useState(filters.q)
  const queue = useCaseQueue(queueQuery(filters))

  const update = (change: Partial<QueueFilters>) =>
    setParams(queueParams({ ...filters, page: 0, ...change }), { replace: 'page' in change ? false : true })

  // The search applies after a short pause in typing.
  useEffect(() => {
    if (search.trim() === filters.q.trim()) return
    const t = setTimeout(() => setParams(queueParams({ ...filters, q: search, page: 0 }), { replace: true }), 350)
    return () => clearTimeout(t)
  }, [search, filters, setParams])

  const total = queue.data?.total ?? null
  const rows = queue.data?.items ?? []

  return (
    <div className={styles.page}>
      <PageHeader
        title="Tekshiruvlar"
        description="Signallardan yoki qo‘lda ochilgan tekshiruvlar: holati, ustuvorligi va mas’uli. Statistik signal huquqiy xulosa emas; tekshiruv uni tahlilchi bilan tasdiqlash yoki rad etish joyi."
        actions={can('cases.create') ? <CreateInvestigationButton variant="primary" /> : undefined}
      />
      <div className={styles.filters} role="group" aria-label="Navbat filtrlari">
        <ChoiceChips
          label="Holat"
          options={STATUS_CHIPS}
          value={filters.status ?? 'all'}
          onChange={(v) => update({ status: v === 'all' ? null : (v as QueueFilters['status']) })}
        />
        <ChoiceChips
          label="Ustuvorlik"
          options={PRIORITY_CHIPS}
          value={filters.priority ?? 'any'}
          onChange={(v) => update({ priority: v === 'any' ? null : (v as QueueFilters['priority']) })}
        />
        <div className={styles.row}>
          <TextField
            label="Qidirish"
            placeholder="Raqam yoki nomi"
            value={search}
            onChange={setSearch}
            className={styles.search}
          />
          <Switch isSelected={filters.mine} onChange={(mine) => update({ mine })}>
            Men mas’ul bo‘lganlar
          </Switch>
        </div>
      </div>
      {queue.isPending ? (
        <Skeleton shape="block" height="16rem" />
      ) : queue.isError ? (
        isForbidden(queue.error) ? (
          <PermissionDenied
            headingLevel={2}
            title="Tekshiruvlar: ruxsat yo‘q"
            description="Navbatni ko‘rish uchun “cases.read” huquqi kerak."
          />
        ) : (
          <ErrorState
            headingLevel={2}
            title="Tekshiruvlar yuklanmadi"
            description={problemMessage(queue.error)}
            onRetry={() => queue.refetch()}
            isRetrying={queue.isFetching}
          />
        )
      ) : rows.length === 0 && filters.page === 0 ? (
        <EmptyState
          icon="inbox"
          headingLevel={2}
          title="Tekshiruv topilmadi"
          description={
            filters.q || filters.priority || filters.mine || filters.status !== 'active'
              ? 'Tanlangan filtrlar bo‘yicha tekshiruv yo‘q.'
              : 'Hali faol tekshiruv yo‘q. Tekshiruv signal kartasidan yoki shu yerdan qo‘lda ochiladi.'
          }
        />
      ) : (
        <>
          <Table
            caption="Tekshiruvlar navbati"
            hideCaption
            columns={COLUMNS}
            rows={rows}
            getRowId={(c) => c.id}
            layout="auto"
            isRowHighlighted={(c) => c.priority === 'high' && !c.status.startsWith('closed')}
          />
          <Pagination
            label="Tekshiruvlar sahifalari"
            hasPrevious={filters.page > 0}
            hasNext={total !== null ? (filters.page + 1) * PAGE_SIZE < total : rows.length === PAGE_SIZE}
            onPrevious={() => update({ page: filters.page - 1 })}
            onNext={() => update({ page: filters.page + 1 })}
            summary={
              total !== null
                ? `${formatNumber(filters.page * PAGE_SIZE + 1)}–${formatNumber(filters.page * PAGE_SIZE + rows.length)} / ${formatNumber(total)}`
                : undefined
            }
          />
        </>
      )}
    </div>
  )
}
