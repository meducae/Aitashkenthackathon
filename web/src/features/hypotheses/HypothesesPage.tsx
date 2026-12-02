/**
 * Investigation hypotheses workspace (directive 07, `<frontend_investigation_workspace>`; route decision 16): the
 * event, observed against expected price, the hypothesis matrix, the evidence inspector, the factor explanation, the
 * counterfactual laboratory and the action queue of one case. Every value comes from the hypotheses API over the
 * current snapshot. The selected event, run and hypothesis live in the URL (?hodisa=&run=&gipoteza=).
 */
import { useMemo, useState } from 'react'
import { useParams, useSearchParams } from 'react-router'
import { ApiProblem, problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import { Badge, Breadcrumbs, Button, NotFoundState, Notice, PageHeader, PermissionDenied, Select, Skeleton, VisuallyHidden } from '../../design-system/components'
import { formatDate } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { ActionQueue } from './ActionQueue'
import {
  useCase,
  useCreateEvent,
  useEvaluate,
  useEvidenceGraph,
  useExplanation,
  useMarketEvents,
  useMatrix,
  useObservedExpected,
  useRecommendedActions,
  type CaseRef,
} from './api'
import type { MarketEvent } from './contract.draft'
import { CounterfactualLab } from './CounterfactualLab'
import { EventSummary } from './EventSummary'
import { EvidenceInspector } from './EvidenceInspector'
import { FactorRegion } from './FactorRegion'
import { HypothesisMatrixRegion } from './HypothesisMatrixRegion'
import { CASE_STATUS_UZ, CLOSED_STATUSES, EVENT_TYPE_UZ, eventSourceOf, scopeEventOf } from './model'
import { ObservedExpectedRegion } from './ObservedExpectedRegion'
import { QueryBlock, Region } from './parts'
import styles from './HypothesesPage.module.css'

export default function HypothesesPage() {
  const { caseId = '' } = useParams()
  const caseQ = useCase(caseId)
  const crumbs = (
    <Breadcrumbs
      items={[
        { label: 'Tekshiruvlar', href: '/tekshiruvlar' },
        { label: caseQ.data?.number ?? 'Tekshiruv', href: `/tekshiruvlar/${encodeURIComponent(caseId)}` },
        { label: 'Gipotezalar' },
      ]}
    />
  )
  const header = (
    <PageHeader
      title={caseQ.data ? `Gipotezalar: ${caseQ.data.title}` : 'Gipotezalar'}
      description="Narx hodisasining iqtisodiy tushuntirishlari dalillar bilan tekshiriladi. Holatlar ehtimollik emas; natija — tahlilchi uchun yo‘nalish, qonunbuzarlik xulosasi emas."
      breadcrumbs={crumbs}
      meta={
        caseQ.data ? (
          <span className={styles.headerMeta}>
            <Badge size="sm" tone="neutral" icon="courthouse">
              {CASE_STATUS_UZ[caseQ.data.status]}
            </Badge>
            {caseQ.data.data_classes.map((c) => (
              <DataClassBadge key={c} value={c} size="sm" />
            ))}
          </span>
        ) : undefined
      }
    />
  )
  if (caseQ.isPending) {
    return (
      <>
        {header}
        <Skeleton shape="block" height="16rem" />
      </>
    )
  }
  if (caseQ.error || !caseQ.data) {
    const status = caseQ.error instanceof ApiProblem ? caseQ.error.status : null
    return (
      <>
        {header}
        {status === 404 ? (
          <NotFoundState title="Tekshiruv topilmadi" backHref="/tekshiruvlar" backLabel="Tekshiruvlarga qaytish" />
        ) : status === 403 ? (
          <PermissionDenied />
        ) : (
          <Notice tone="critical" title="Tekshiruv yuklanmadi" action={<Button size="sm" variant="secondary" onPress={() => void caseQ.refetch()}>Qayta urinish</Button>}>
            {problemMessage(caseQ.error)}
          </Notice>
        )}
      </>
    )
  }
  return (
    <>
      {header}
      <CaseWorkspace caseRef={caseQ.data} />
    </>
  )
}

function CaseWorkspace({ caseRef }: { caseRef: CaseRef }) {
  const eventsQ = useMarketEvents(caseRef.id)
  const [params, setParams] = useSearchParams()
  const { can } = useAuth()
  const canWrite = can('cases.edit') && caseRef.permissions.includes('edit') && !CLOSED_STATUSES.has(caseRef.status)
  return (
    <div className={styles.page}>
      {CLOSED_STATUSES.has(caseRef.status) && (
        <Notice tone="info" title="Tekshiruv yopilgan">
          Yopilgan tekshiruv faqat o‘qish uchun: natijalar va tarix ko‘rinadi, yangi baholash yoki yozuv qo‘shilmaydi.
        </Notice>
      )}
      <QueryBlock q={eventsQ} label="Bozor hodisalari" height="10rem">
        {(events) => {
          if (events.length === 0) return <NoEvent caseRef={caseRef} canWrite={canWrite} />
          const eventId = params.get('hodisa') ?? events[0].event_id
          const event = events.find((e) => e.event_id === eventId) ?? events[0]
          return (
            <>
              {events.length > 1 && (
                <Select
                  label="Bozor hodisasi"
                  options={events.map((e) => ({ id: e.event_id, label: `${EVENT_TYPE_UZ[e.event_type]} · ${e.product_label} · ${formatDate(e.observation_start)}` }))}
                  selectedKey={event.event_id}
                  onSelectionChange={(k) =>
                    setParams((p) => {
                      p.set('hodisa', String(k))
                      p.delete('gipoteza')
                      p.delete('run')
                      return p
                    })
                  }
                />
              )}
              <EventWorkspace key={event.event_id} caseRef={caseRef} event={event} canWrite={canWrite} />
            </>
          )
        }}
      </QueryBlock>
    </div>
  )
}

/**
 * A case without a market event: the real ways to make one, by normalizing one of the case's signals or the case's
 * own scope (dataset, product, period and its sellers or district, else the market median series) into an event.
 */
function NoEvent({ caseRef, canWrite }: { caseRef: CaseRef; canWrite: boolean }) {
  const create = useCreateEvent(caseRef.id)
  const scope = scopeEventOf(caseRef)
  return (
    <Region id="hodisa" no={1} title="Hodisa">
      <p className={styles.text}>Bu tekshiruvda hali bozor hodisasi yo‘q. Gipotezalar hodisaga nisbatan baholanadi.</p>
      {scope && (
        <div className={styles.inline}>
          <span className={styles.text}>
            Tekshiruv doirasi: {scope.product_key} · {formatDate(scope.observation_start)} – {formatDate(scope.observation_end)} ·{' '}
            {(scope.entity_ids ?? []).length > 0 ? `${(scope.entity_ids ?? []).join(', ')} qatori` : 'bozor median qatori'}
          </span>
          {caseRef.data_classes.map((c) => (
            <DataClassBadge key={c} value={c} size="sm" />
          ))}
          {canWrite && (
            <Button size="sm" variant="secondary" isLoading={create.isPending && create.variables?.origin === 'analyst_interval'} onPress={() => create.mutate(scope)}>
              Oraliqni hodisa sifatida olish
            </Button>
          )}
        </div>
      )}
      {scope && (scope.entity_ids ?? []).length === 0 && (
        <p className={styles.muted}>Doirada sotuvchi yoki tuman ko‘rsatilmagan: hodisa bozorning median narx qatori bo‘yicha tuziladi.</p>
      )}
      {caseRef.signals.length === 0 ? (
        !scope && (
          <p className={styles.muted}>
            Tekshiruvga signal bog‘lanmagan va uning doirasida mahsulot yoki davr yo‘q. Hodisa signal, epizod yoki tahlilchi tanlagan oraliqdan
            tuziladi.
          </p>
        )
      ) : (
        <ul className={styles.plain}>
          {caseRef.signals.map((s) => (
            <li key={s.signal_key} className={styles.inline}>
              <span className={styles.text}>
                {s.title} · {formatDate(s.period_start)} – {formatDate(s.period_end)}
              </span>
              <DataClassBadge value={s.data_class} size="sm" />
              {canWrite && (
                <Button
                  size="sm"
                  variant="secondary"
                  isLoading={create.isPending && create.variables?.signal_id === s.signal_id}
                  onPress={() => create.mutate(eventSourceOf(s))}
                >
                  Hodisa sifatida olish
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {create.error && (
        <Notice tone="critical" title="Hodisa tuzilmadi">
          {problemMessage(create.error)}
        </Notice>
      )}
    </Region>
  )
}

function EventWorkspace({ caseRef, event, canWrite }: { caseRef: CaseRef; event: MarketEvent; canWrite: boolean }) {
  const [params, setParams] = useSearchParams()
  const { can } = useAuth()
  const runParam = params.get('run') ?? undefined
  const matrixQ = useMatrix(caseRef.id, event.event_id, runParam)
  const run = matrixQ.data?.run ?? null
  const runId = run?.run_id ?? null
  const oeQ = useObservedExpected(caseRef.id, event.event_id, runId, matrixQ.isSuccess)
  const explanationId = oeQ.data?.expected?.model.kind === 'price_explanation' ? (oeQ.data.expected.model.id ?? null) : null
  const explanationQ = useExplanation(explanationId)
  const graphQ = useEvidenceGraph(caseRef.id, runId)
  const actionsQ = useRecommendedActions(caseRef.id, runId)
  const evaluate = useEvaluate(caseRef.id)
  const requests = useMemo(() => new Map((actionsQ.data?.evidence_requests ?? []).map((r) => [r.request_id, r])), [actionsQ.data])
  const selectedId = params.get('gipoteza')
  const selectedRow = matrixQ.data?.rows.find((r) => r.hypothesis_id === selectedId)
  const [announce, setAnnounce] = useState('')
  const select = (id: string) => {
    setParams((p) => {
      p.set('gipoteza', id)
      return p
    })
    setAnnounce(`${id} tanlandi`)
    document.getElementById('dalillar')?.scrollIntoView?.({ block: 'start' })
  }
  return (
    <>
      <EventSummary event={event} caseRef={caseRef} run={run} />
      <div className={styles.pair}>
        <QueryBlock q={oeQ} label="Narx qatori" height="20rem">
          {(oe) => <ObservedExpectedRegion event={event} oe={oe} />}
        </QueryBlock>
        <FactorRegion explanationId={explanationId} q={explanationQ} retrospective={run?.retrospective ? (run.retrospective_reasons_uz ?? []) : null} />
      </div>
      <QueryBlock q={matrixQ} label="Gipotezalar matritsasi" height="20rem">
        {(matrix) =>
          matrix.run === null ? (
            <Region id="gipotezalar" no={3} title="Gipotezalar matritsasi">
              <p className={styles.text}>Bu hodisa uchun gipotezalar hali baholanmagan.</p>
              {canWrite ? (
                <div className={styles.actions}>
                  <Button variant="primary" size="sm" isLoading={evaluate.isPending} onPress={() => evaluate.mutate({ event_id: event.event_id })}>
                    Gipotezalarni baholash
                  </Button>
                </div>
              ) : (
                <p className={styles.muted}>Baholashni tekshiruvni tahrirlash huquqi bor a’zo boshlaydi.</p>
              )}
              {evaluate.error && (
                <Notice tone="critical" title="Baholash bajarilmadi">
                  {problemMessage(evaluate.error)}
                </Notice>
              )}
            </Region>
          ) : (
            <div className={styles.inspect}>
              <HypothesisMatrixRegion matrix={matrix} requests={requests} selectedId={selectedId} onSelect={select} />
              <EvidenceInspector caseId={caseRef.id} evaluationId={selectedRow?.evaluation_id ?? null} graph={graphQ.data} canWrite={canWrite} onSelectHypothesis={select} />
            </div>
          )
        }
      </QueryBlock>
      <CounterfactualLab row={selectedRow} canRun={can('simulation.run')} />
      <ActionQueue caseId={caseRef.id} event={event} run={run} q={actionsQ} canWrite={canWrite} onSelectHypothesis={select} attachments={caseRef.evidence ?? []} />
      <VisuallyHidden as="p" role="status" aria-live="polite">
        {announce}
      </VisuallyHidden>
    </>
  )
}
