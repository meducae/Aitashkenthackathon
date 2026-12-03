/**
 * Investigation hypotheses workspace (directive 07, `<frontend_investigation_workspace>`; route decision 16; layout
 * directive 08): the event as a top strip; observed against expected price with the hypothesis matrix under it beside
 * the sticky evidence inspector (which opens the counterfactual laboratory as a separate drawer); the factor
 * explanation and the action queue below. Every value comes from the hypotheses API over the
 * current snapshot. The selected event, run and hypothesis live in the URL (?hodisa=&run=&gipoteza=).
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { useParams, useSearchParams } from 'react-router'
import { ApiProblem, problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import { Badge, Breadcrumbs, Button, Link, NotFoundState, Notice, PageHeader, PermissionDenied, Select, Skeleton, VisuallyHidden } from '../../design-system/components'
import { formatDate } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { ActionQueue } from './ActionQueue'
import {
  isServiceMissing,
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
import type { MarketEvent } from '../../api/generated/contracts'
import { EventSummary } from './EventSummary'
import { EvidenceInspector } from './EvidenceInspector'
import { FactorRegion } from './FactorRegion'
import { HypothesisMatrixRegion } from './HypothesisMatrixRegion'
import { flowSteps, InvestigationFlowBlock } from './blocks'
import { CASE_STATUS_UZ, CLOSED_STATUSES, EVENT_TYPE_UZ, eventSourceOf, PRICE_TYPE_UZ, priceTypeChoices, scopeEventOf } from './model'
import { ObservedExpectedRegion } from './ObservedExpectedRegion'
import { ProblemNotice, QueryBlock, Region, ServicePending } from './parts'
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
      {isServiceMissing(eventsQ.error) ? (
        <WorkspacePending caseId={caseRef.id} error={eventsQ.error} onRetry={() => void eventsQ.refetch()} />
      ) : (
        <QueryBlock q={eventsQ} label="Bozor hodisalari" height="10rem">
          {(events) => {
            // Keyed by the scope it offers: a changed scope starts over, without a stale price-type choice.
            if (events.length === 0) return <NoEvent key={scopeKey(caseRef)} caseRef={caseRef} canWrite={canWrite} />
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
                <EventWorkspace key={event.event_id} caseRef={caseRef} event={event} eventCount={events.length} canWrite={canWrite} />
              </>
            )
          }}
        </QueryBlock>
      )}
    </div>
  )
}

/**
 * The hypotheses API is not deployed on this server yet: say so plainly, name what the workspace will hold, and lead
 * back to the case, which works without it. Nothing is computed or shown in its place.
 */
function WorkspacePending({ caseId, error, onRetry }: { caseId: string; error: unknown; onRetry: () => void }) {
  return (
    <Region id="hodisa" no={1} title="Gipotezalar ish maydoni">
      <ServicePending what="Gipotezalar" error={error} onRetry={onRetry} />
      <Link href={`/tekshiruvlar/${encodeURIComponent(caseId)}`}>Tekshiruv sahifasiga qaytish</Link>
    </Region>
  )
}

/**
 * A case without a market event: the real ways to make one, by normalizing one of the case's signals or the case's
 * own scope (dataset, product, period and its sellers or district, else the market median series) into an event.
 */
/** The identity of the scope NoEvent offers as an interval event. */
function scopeKey(c: CaseRef): string {
  const s = scopeEventOf(c)
  return s ? JSON.stringify(s) : 'none'
}

function NoEvent({ caseRef, canWrite }: { caseRef: CaseRef; canWrite: boolean }) {
  const create = useCreateEvent(caseRef.id)
  const scope = scopeEventOf(caseRef)
  // The interval's series holds several price types (never mixed): the server lists them and the analyst picks one.
  // Kept in state so the choice stays on screen while the chosen type is submitted.
  const offered = create.variables?.origin === 'analyst_interval' ? priceTypeChoices(create.error) : []
  const [priceTypes, setPriceTypes] = useState<string[]>([])
  if (offered.length > 0 && offered.join('\u0001') !== priceTypes.join('\u0001')) setPriceTypes(offered)
  // The pressed button gives way to the choice, so focus moves to the first type instead of falling to the page.
  const choiceRef = useRef<HTMLDivElement>(null)
  const choosing = priceTypes.length > 0
  useEffect(() => {
    if (choosing) choiceRef.current?.querySelector('button')?.focus()
  }, [choosing])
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
          {canWrite && priceTypes.length === 0 && (
            <Button size="sm" variant="secondary" isLoading={create.isPending && create.variables?.origin === 'analyst_interval'} onPress={() => create.mutate(scope)}>
              Oraliqni hodisa sifatida olish
            </Button>
          )}
        </div>
      )}
      {scope && canWrite && priceTypes.length > 0 && (
        <div ref={choiceRef} className={styles.inline} role="group" aria-label="Hodisa uchun narx turi">
          <span className={styles.text}>Qatorda bir nechta narx turi bor va ular aralashtirilmaydi; birini tanlang:</span>
          {priceTypes.map((t) => (
            <Button
              key={t}
              size="sm"
              variant="secondary"
              isLoading={create.isPending && create.variables?.price_type === t}
              // One event per interval: no second type while a request is in flight.
              isDisabled={create.isPending}
              onPress={() => create.mutate({ ...scope, price_type: t })}
            >
              {PRICE_TYPE_UZ[t] ?? t}
            </Button>
          ))}
        </div>
      )}
      {scope && (scope.entity_ids ?? []).length === 0 && (
        <p className={styles.muted}>Doirada sotuvchi yoki tuman ko‘rsatilmagan: hodisa bozorning median narx qatori bo‘yicha tuziladi.</p>
      )}
      {caseRef.signals.length === 0 ? (
        !scope && (
          <p className={styles.muted}>Signal yoki doira yo‘q: hodisa signal, epizod yoki tanlangan oraliqdan tuziladi.</p>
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
      {create.error && offered.length === 0 && (
        <ProblemNotice title="Hodisa tuzilmadi" error={create.error} />
      )}
    </Region>
  )
}

function EventWorkspace({ caseRef, event, eventCount, canWrite }: { caseRef: CaseRef; event: MarketEvent; eventCount: number; canWrite: boolean }) {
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
  const selectedRow = matrixQ.data?.rows.find((r) => r.hypothesis_id === selectedId) ?? null
  const [announce, setAnnounce] = useState('')
  const select = (id: string) => {
    setParams((p) => {
      p.set('gipoteza', id)
      return p
    })
    setAnnounce(`${id} tanlandi`)
    // Bring the inspector into view only when it is not: beside the matrix it is sticky, but not from the lower band.
    const inspector = document.getElementById('dalillar')
    const top = inspector?.getBoundingClientRect?.().top
    if (inspector && top !== undefined && (top < 0 || top > window.innerHeight)) inspector.scrollIntoView?.({ block: 'start' })
  }
  return (
    <>
      <EventSummary event={event} caseRef={caseRef} run={run} />
      <InvestigationFlowBlock
        steps={flowSteps({ signals: caseRef.signals.length, events: eventCount, matrix: matrixQ.data ?? null, graph: graphQ.data ?? null, actions: actionsQ.data ?? null })}
      />
      <div className={styles.workspace}>
        <div className={styles.main}>
          <QueryBlock q={oeQ} label="Narx qatori" height="22rem">
            {(oe) => <ObservedExpectedRegion event={event} oe={oe} />}
          </QueryBlock>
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
                    <ProblemNotice title="Baholash bajarilmadi" error={evaluate.error} />
                  )}
                </Region>
              ) : (
                <HypothesisMatrixRegion matrix={matrix} requests={requests} selectedId={selectedId} onSelect={select} />
              )
            }
          </QueryBlock>
        </div>
        <div className={styles.aside}>
          <EvidenceInspector
            caseId={caseRef.id}
            evaluated={Boolean(run)}
            row={selectedRow}
            graph={graphQ.data}
            canWrite={canWrite}
            canSimulate={can('simulation.run')}
            onSelectHypothesis={select}
          />
        </div>
      </div>
      <div className={styles.lower}>
        <FactorRegion explanationId={explanationId} q={explanationQ} retrospective={run?.retrospective ? (run.retrospective_reasons_uz ?? []) : null} />
        <ActionQueue caseId={caseRef.id} event={event} run={run} q={actionsQ} canWrite={canWrite} onSelectHypothesis={select} attachments={caseRef.evidence ?? []} />
      </div>
      <VisuallyHidden as="p" role="status" aria-live="polite">
        {announce}
      </VisuallyHidden>
    </>
  )
}
