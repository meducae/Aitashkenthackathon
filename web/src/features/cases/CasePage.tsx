/**
 * One investigation (/tekshiruvlar/:caseId): what is examined and why, the linked signals with a way back to the matrix
 * or episode they came from, the frozen evidence in time order, notes, the decision, members, reports and the full
 * history. What the current user may do is the server's CaseDetail.permissions and allowed_transitions.
 */
import { useParams } from 'react-router'
import { problemMessage } from '../../api/client'
import {
  Badge,
  Breadcrumbs,
  DemoBadge,
  DescriptionList,
  ErrorState,
  NotFoundState,
  Notice,
  PageHeader,
  PermissionDenied,
  Section,
  Skeleton,
} from '../../design-system/components'
import { formatDate, formatDateTime } from '../../lib/format'
import { useDatasets } from '../uzex/api'
import { isForbidden, isNotFound, useCase } from './api'
import { EvidencePanel } from './EvidencePanel'
import { CLOSED_STATUSES, DEMO_CASE_DESCRIPTION, PRIORITY, STATUS } from './model'
import { NotesPanel } from './NotesPanel'
import { PriorityPanel } from './PriorityPanel'
import { HistoryPanel, MembersPanel, ReportsPanel } from './SidePanels'
import { SignalsPanel } from './SignalsPanel'
import { StatusActions } from './StatusActions'
import styles from './CasePage.module.css'
import type { CaseDetail } from './types'

function Overview({ detail }: { detail: CaseDetail }) {
  // Names from the surveillance catalogue; without it (no access, no snapshot) the codes stay.
  const dataset = useDatasets().data?.find((d) => d.dataset_id === detail.dataset_id)
  const product = dataset?.products.find((p) => p.product_key === detail.product_key)
  return (
    <DescriptionList
      layout="stacked"
      items={[
        { id: 'lead', term: 'Mas’ul', description: detail.lead?.display_name ?? '—' },
        {
          id: 'dataset',
          term: 'To‘plam',
          description: detail.dataset_id ? (dataset?.label ?? <code>{detail.dataset_id}</code>) : '—',
        },
        {
          id: 'product',
          term: 'Mahsulot',
          description: detail.product_key ? (product?.label ?? <code>{detail.product_key}</code>) : '—',
        },
        {
          id: 'entities',
          term: 'Sub’ektlar',
          description: (detail.entity_ids ?? []).length ? (
            <code>{(detail.entity_ids ?? []).join(', ')}</code>
          ) : (
            'Bozor (sub’ekt ko‘rsatilmagan)'
          ),
        },
        // the area an aggregate covers (decision 22: a district is not a competitive market)
        { id: 'area', term: 'Qamrov hududi', description: detail.market_id ? <code>{detail.market_id}</code> : '—' },
        {
          id: 'period',
          term: 'Davr',
          description:
            detail.period_start || detail.period_end
              ? `${formatDate(detail.period_start)} — ${formatDate(detail.period_end)}`
              : '—',
        },
        { id: 'created', term: 'Ochilgan', description: formatDateTime(detail.created_at) },
        { id: 'updated', term: 'Oxirgi o‘zgarish', description: formatDateTime(detail.updated_at) },
      ]}
    />
  )
}

export default function CasePage() {
  const { caseId } = useParams()
  const query = useCase(caseId)

  if (query.isPending) return <Skeleton shape="block" height="24rem" />
  if (query.isError) {
    return isNotFound(query.error) ? (
      <NotFoundState
        headingLevel={1}
        title="Tekshiruv topilmadi"
        description="Bunday tekshiruv yo‘q yoki siz uning a’zosi emassiz."
        backHref="/tekshiruvlar"
        backLabel="Tekshiruvlar navbati"
      />
    ) : isForbidden(query.error) ? (
      // a permission denial cannot succeed on retry: no «Qayta urinish» (review, directive 14 §3)
      <PermissionDenied
        headingLevel={1}
        title="Tekshiruv: ruxsat yo‘q"
        description="Tekshiruvni ko‘rish uchun “cases.read” huquqi kerak."
      />
    ) : (
      <ErrorState
        headingLevel={1}
        title="Tekshiruv yuklanmadi"
        description={problemMessage(query.error)}
        onRetry={() => query.refetch()}
        isRetrying={query.isFetching}
      />
    )
  }
  const detail = query.data
  const closed = CLOSED_STATUSES.has(detail.status)

  return (
    <div className={styles.page}>
      <PageHeader
        breadcrumbs={
          <Breadcrumbs
            items={[
              { label: 'Tekshiruvlar', href: '/tekshiruvlar' },
              { label: detail.number },
            ]}
          />
        }
        eyebrow={detail.number}
        title={detail.title}
        meta={
          <span className={styles.badges}>
            <Badge tone={STATUS[detail.status].tone} icon={STATUS[detail.status].icon}>
              {STATUS[detail.status].label}
            </Badge>
            <Badge tone={PRIORITY[detail.priority].tone} icon={PRIORITY[detail.priority].icon}>
              Ustuvorlik: {PRIORITY[detail.priority].label}
            </Badge>
            {detail.demo && <DemoBadge size="md" description={DEMO_CASE_DESCRIPTION} />}
          </span>
        }
        actions={<StatusActions detail={detail} />}
      />
      <Notice tone="info" live="off">
        Statistik signal huquqiy xulosa emas. Tekshiruv signalni dalillar va muqobil izohlar bilan tekshirish uchun;
        ustuvorlik navbat tartibi, ehtimollik emas.
      </Notice>
      <div className={styles.layout}>
        <div className={styles.main}>
          <Section title="Nima tekshiriladi" level={2}>
            <p className={styles.summary}>{detail.summary}</p>
            {closed && detail.outcome_rationale && (
              <Notice tone="success" live="off" title={`Qaror: ${STATUS[detail.status].label}`}>
                {detail.outcome_rationale}
                {detail.closed_at ? ` (${formatDateTime(detail.closed_at)})` : ''}
              </Notice>
            )}
          </Section>
          <Section title="Ustuvorlik asosi" level={2}>
            <PriorityPanel detail={detail} />
          </Section>
          <Section title={`Bog‘langan signallar (${detail.signals.length})`} level={2}>
            <SignalsPanel detail={detail} />
          </Section>
          <Section title={`Dalillar (${detail.evidence.length})`} level={2}>
            <EvidencePanel detail={detail} />
          </Section>
          <Section title="Izohlar" level={2}>
            <NotesPanel detail={detail} />
          </Section>
        </div>
        <aside className={styles.side} aria-label="Tekshiruv ma’lumotlari">
          <Section title="Ma’lumot" level={2}>
            <Overview detail={detail} />
          </Section>
          <Section title="A’zolar" level={2}>
            <MembersPanel detail={detail} />
          </Section>
          <Section title="Hisobotlar" level={2}>
            <ReportsPanel detail={detail} />
          </Section>
          <Section title="Tarix" level={2}>
            <HistoryPanel caseId={detail.id} />
          </Section>
        </aside>
      </div>
    </div>
  )
}
