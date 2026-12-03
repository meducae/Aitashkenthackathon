/**
 * /ai-analyst, the research canvas (directives 08 and 09 §14): a collapsible rail of research sessions, the canvas of
 * one question (its answer's server-validated blocks laid out by intent, the tool steps while it streams, the session's
 * other questions one click away), the command bar docked under it (standard or deep analysis, the inherited scope,
 * stop) and the inspector with the evidence of the selected block or the whole answer. Text outside blocks is never
 * shown.
 */
import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, useState, useSyncExternalStore } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { ApiProblem, problemMessage } from '../../api/client'
import type { SessionState, TurnOut } from '../../api/generated/contracts'
import type { ChartSelection, Suggestion } from '../../api/generated/openapi'
import {
  Badge,
  Button,
  ConfirmDialog,
  DemoBadge,
  EmptyState,
  ErrorState,
  IconButton,
  Notice,
  PageHeader,
  PermissionDenied,
  SegmentedControl,
  Skeleton,
  TextArea,
  TextField,
  VisuallyHidden,
} from '../../design-system/components'
import { formatDateTime, formatDuration, formatNumber } from '../../lib/format'
import {
  analystKeys,
  useAnalystStatus,
  useCreateSession,
  useDeleteSession,
  useObservationDatasets,
  useSession,
  useSessions,
  useStoredResults,
  useSuggestions,
} from './api'
import { BlockActionsProvider } from './blocks'
import { Canvas } from './Canvas'
import { AnalystMascot } from './AnalystMascot'
import { ContextChip } from './ContextChip'
import { contextFromSearch, withoutContext } from './context'
import { Inspector } from './Inspector'
import { clearLiveRun, runQuestion, stopRun, useLiveRun } from './liveRun'
import { evidenceState } from './mascotState'
import { type Block, EVIDENCE_PANEL_ID, type LiveRun, type Mode, MODE_LABELS, isActive, scopeNames, turnResultIds } from './model'
import { ToolRows } from './ToolRows'
import styles from './Analyst.module.css'

const MODES = [
  { id: 'standard', label: MODE_LABELS.standard },
  { id: 'deep', label: MODE_LABELS.deep },
] as const

const MARKET_LABELS: Record<string, string> = {
  exchange_wholesale: 'Birja (ulgurji)',
  retail: 'Chakana',
  fiscal_retail: 'Fiskal cheklar',
  reference_statistics: 'Statistika',
}

interface Exchange {
  key: string
  question: TurnOut | null
  answer: TurnOut | null
}

function pairTurns(turns: readonly TurnOut[]): Exchange[] {
  const out: Exchange[] = []
  for (const turn of turns) {
    if (turn.role === 'user') out.push({ key: turn.id, question: turn, answer: null })
    else if (out.length && !out[out.length - 1].answer) out[out.length - 1].answer = turn
    else out.push({ key: turn.id, question: null, answer: turn })
  }
  return out
}

// ------------------------------------------------------------------------------------------------ sessions

function SessionList({ activeId }: { activeId: string | undefined }) {
  const [q, setQ] = useState('')
  const sessions = useSessions(q)
  const remove = useDeleteSession()
  const navigate = useNavigate()
  const [pendingDelete, setPendingDelete] = useState<{ id: string; title: string } | null>(null)

  return (
    <nav className={styles.sessions} aria-label="Tahlil sessiyalari">
      <Button
        variant="ai"
        iconStart="plus"
        fullWidth
        onPress={() => {
          clearLiveRun()
          navigate('/ai-analyst')
        }}
      >
        Yangi tahlil
      </Button>
      <TextField label="Sessiyalarni qidirish" placeholder="Savol yoki nom" value={q} onChange={setQ} />
      {sessions.isError ? (
        <Notice tone="critical" live="off">
          {problemMessage(sessions.error)}
        </Notice>
      ) : null}
      {sessions.isLoading ? <Skeleton lines={4} /> : null}
      <ul className={styles.sessionItems}>
        {(sessions.data?.items ?? []).map((s) => (
          <li key={s.id} className={styles.sessionItem} aria-current={s.id === activeId ? 'page' : undefined}>
            <a
              href={`/ai-analyst/${s.id}`}
              onClick={(event) => {
                event.preventDefault()
                navigate(`/ai-analyst/${s.id}`)
              }}
            >
              <span className={styles.sessionTitle}>{s.title}</span>
              <span className={styles.muted}>
                {formatDateTime(s.updated_at)} · {formatNumber(Math.ceil(s.turn_count / 2))} savol
              </span>
            </a>
            <IconButton icon="close" label={`«${s.title}» sessiyasini o‘chirish`} size="sm" variant="tertiary" onPress={() => setPendingDelete({ id: s.id, title: s.title })} />
          </li>
        ))}
      </ul>
      {sessions.data && sessions.data.items.length === 0 ? <p className={styles.muted}>{q ? 'Mos sessiya topilmadi.' : 'Hali sessiya yo‘q.'}</p> : null}
      <ConfirmDialog
        title="Sessiyani o‘chirish"
        consequence={pendingDelete ? `«${pendingDelete.title}» ro‘yxatdan olib tashlanadi.` : ''}
        confirmLabel="O‘chirish"
        tone="danger"
        isOpen={pendingDelete !== null}
        onOpenChange={(open) => (open ? undefined : setPendingDelete(null))}
        onConfirm={async () => {
          if (!pendingDelete) return
          await remove.mutateAsync(pendingDelete.id)
          if (pendingDelete.id === activeId) navigate('/ai-analyst')
          setPendingDelete(null)
        }}
      />
    </nav>
  )
}

// ------------------------------------------------------------------------------------------------ canvas

/** What the canvas shows: one question and its answer, persisted or streaming in this tab. */
interface Shown {
  key: string // the exchange key, or 'live'
  question: string
  mode: string | null | undefined
  blocks: readonly Block[]
  runId: string | null
  answered: boolean
  live: LiveRun | null
}

function shownOf(e: Exchange): Shown {
  return {
    key: e.key,
    question: e.question?.text ?? '',
    mode: e.question?.mode,
    blocks: e.answer?.blocks ?? [],
    runId: e.answer?.run_id ?? null,
    answered: e.answer !== null,
    live: null,
  }
}

function TurnNav({ items, current, onPick }: { items: readonly Shown[]; current: string; onPick: (key: string) => void }) {
  if (items.length < 2) return null
  return (
    <nav aria-label="Sessiyadagi savollar">
      <ol className={styles.turnNav}>
        {items.map((item, i) => (
          <li key={item.key}>
            <button
              type="button"
              className={styles.turnTab}
              aria-current={item.key === current ? 'true' : undefined}
              onClick={() => onPick(item.key)}
              title={item.question}
            >
              <span className={styles.turnNumber}>{formatNumber(i + 1)}</span>
              <span className={styles.turnText}>{item.question}</span>
            </button>
          </li>
        ))}
      </ol>
    </nav>
  )
}

function RunFooter({ run }: { run: LiveRun }) {
  if (run.status === 'failed' && run.error) {
    return (
      <Notice tone="critical" live="auto" title="Tahlil yakunlanmadi">
        {run.error.message}
      </Notice>
    )
  }
  if (run.status === 'cancelled') {
    return (
      <Notice tone="info" live="auto">
        Tahlil to‘xtatildi{run.cancelReason === 'client_disconnected' ? ' (aloqa uzildi)' : ''}.
      </Notice>
    )
  }
  if (run.status === 'succeeded') {
    return (
      <p className={styles.runMeta}>
        {formatDuration(run.durationMs)} · {formatNumber(run.toolCallCount ?? 0)} vosita chaqiruvi · {formatNumber((run.usage?.input_tokens ?? 0) + (run.usage?.cache_read_tokens ?? 0) + (run.usage?.cache_write_tokens ?? 0))} kirish va{' '}
        {formatNumber(run.usage?.output_tokens ?? 0)} chiqish tokeni{run.model ? ` · ${run.model}` : ''}
      </p>
    )
  }
  return (
    <p className={styles.runMeta} role="status">
      {run.status === 'connecting' ? 'So‘rov yuborilmoqda…' : `Tahlil davom etmoqda${run.model ? ` (${run.model})` : ''}…`}
    </p>
  )
}

function ScopeLine({ state }: { state: SessionState | undefined }) {
  const keys = state?.product_keys ?? []
  const datasets = useObservationDatasets(Boolean(state?.dataset_id || keys.length))
  if (!state) return null
  const names = scopeNames(state.dataset_id, keys, datasets.data)
  const parts: string[] = []
  if (names.dataset) parts.push(names.dataset)
  if (names.products.length) parts.push(names.products.join(', '))
  if (state.market_type) parts.push(MARKET_LABELS[state.market_type] ?? state.market_type)
  if (state.period_start || state.period_end) parts.push(`${state.period_start ?? '…'} – ${state.period_end ?? '…'}`)
  if (parts.length === 0) return null
  return (
    <p className={styles.scope}>
      <span className={styles.muted}>Doira (keyingi savollar uchun):</span>{' '}
      {parts.map((p, i) => (
        <Badge key={`${i}-${p}`} size="sm" tone="neutral">
          {p}
        </Badge>
      ))}
    </p>
  )
}

function Suggestions({ onAsk, disabled }: { onAsk: (question: string) => void; disabled: boolean }) {
  const suggestions = useSuggestions()
  if (suggestions.isLoading) return <Skeleton lines={4} />
  if (suggestions.isError) return <Notice tone="critical" live="off">{problemMessage(suggestions.error)}</Notice>
  return (
    <ul className={styles.suggestions} aria-label="Mavjud ma’lumotga mos savollar">
      {(suggestions.data ?? []).map((s: Suggestion) => (
        <li key={s.question} className={styles.suggestion}>
          <strong>{s.label}</strong>
          {s.demo ? <DemoBadge size="sm" /> : null}
          <span className={styles.text}>{s.question}</span>
          {s.requires?.length ? (
            <span className={styles.muted}>Hozircha mumkin emas: {s.requires.join('; ')}</span>
          ) : (
            <Button size="sm" variant="ai" iconStart="send" isDisabled={disabled} onPress={() => onAsk(s.question)}>
              Shu savolni berish
            </Button>
          )}
        </li>
      ))}
    </ul>
  )
}

// ------------------------------------------------------------------------------------------------ page

// The layout's one-column breakpoint (Analyst.module.css).
const NARROW = '(max-width: 760px)'
const narrowQuery = () => (typeof window.matchMedia === 'function' ? window.matchMedia(NARROW) : null)

function useNarrow(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const m = narrowQuery()
      m?.addEventListener('change', onChange)
      return () => m?.removeEventListener('change', onChange)
    },
    () => narrowQuery()?.matches ?? false,
    () => false,
  )
}

export default function AnalystPage() {
  const { sessionId } = useParams()
  const navigate = useNavigate()
  // A view's selection (directive 11 §17), from the URL's terminal keys: it follows the terminal state, goes with every
  // question while it stays, and is dropped from the URL (only `ask`) when the user dismisses it.
  const [params, setParams] = useSearchParams()
  const askContext = useMemo(() => contextFromSearch(params), [params])
  const client = useQueryClient()
  const status = useAnalystStatus()
  const session = useSession(sessionId)
  const live = useLiveRun(sessionId)
  const create = useCreateSession()
  const [text, setText] = useState('')
  const [mode, setMode] = useState<Mode>('standard')
  // The session rail is open on the empty start screen and folded while a question is on the canvas, so the canvas
  // gets the width; on one-column screens it starts folded so the question comes first. The user's toggle wins.
  const [railChoice, setRailChoice] = useState<boolean | null>(null)
  const narrow = useNarrow()
  const railOpen = railChoice ?? (!sessionId && !narrow)
  // The question on the canvas (null: the latest) and the block in the inspector (null: the whole answer). Both belong
  // to one session, so switching sessions resets them.
  const [view, setView] = useState<{ session: string | undefined; turn: string | null; block: number | null }>({
    session: sessionId,
    turn: null,
    block: null,
  })
  const current = view.session === sessionId ? view : { session: sessionId, turn: null, block: null }
  const pickTurn = useCallback((turn: string | null) => setView({ session: sessionId, turn, block: null }), [sessionId])
  const pickBlock = useCallback((block: number | null) => setView((v) => ({ ...(v.session === sessionId ? v : { session: sessionId, turn: null }), block })), [sessionId])
  const [announce, setAnnounce] = useState('')

  const configured = status.data?.configured ?? false
  const running = isActive(live)
  const canAsk = configured && !running

  const exchanges = useMemo(() => pairTurns(session.data?.turns ?? []), [session.data])
  // The run streamed in this tab replaces its persisted copy until the user moves on.
  const items: Shown[] = useMemo(() => {
    const runId = live?.runId ?? null
    const persisted = (runId ? exchanges.filter((e) => e.answer?.run_id !== runId) : exchanges).map(shownOf)
    if (!live) return persisted
    const streamed: Shown = {
      key: 'live',
      question: live.question,
      mode: live.mode,
      blocks: live.blocks.map((b) => b.block),
      runId: live.runId,
      answered: true,
      live,
    }
    return [...persisted, streamed]
  }, [exchanges, live])
  const shown = items.find((item) => item.key === current.turn) ?? items[items.length - 1] ?? null
  // Mezon's «Dalil tayyor» needs the answer's cited results loaded with rows (the inspector reads the same queries)
  const citedIds = useMemo(() => turnResultIds(shown?.blocks ?? []), [shown?.blocks])
  const evidence = evidenceState(useStoredResults(citedIds))
  const openEvidence = useCallback(() => {
    pickBlock(null)
    const panel = document.getElementById(EVIDENCE_PANEL_ID)
    const still = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    panel?.scrollIntoView?.({ block: 'start', behavior: still ? 'auto' : 'smooth' })
    panel?.focus({ preventScroll: true })
  }, [pickBlock])

  const ask = useCallback(
    async (question: string, selection?: ChartSelection) => {
      const trimmed = question.trim()
      if (!trimmed || !configured || running) return
      let id = sessionId
      if (!id) {
        const created = await create.mutateAsync()
        if (!created) return
        id = created.id
        navigate({ pathname: `/ai-analyst/${id}`, search: params.toString() })
      }
      setText('')
      setView({ session: id, turn: 'live', block: null })
      setAnnounce('Tahlil boshlandi.')
      const run = await runQuestion(id, trimmed, mode, selection, askContext)
      setAnnounce(run.status === 'succeeded' ? 'Tahlil yakunlandi.' : run.status === 'cancelled' ? 'Tahlil to‘xtatildi.' : 'Tahlil xato bilan tugadi.')
      await Promise.all([
        client.invalidateQueries({ queryKey: analystKeys.session(id) }),
        client.invalidateQueries({ queryKey: ['analyst', 'sessions'] }),
        client.invalidateQueries({ queryKey: analystKeys.status }),
      ])
    },
    [askContext, client, configured, create, mode, navigate, params, running, sessionId],
  )

  // A role without the analyst permission that opens the page by its URL (the menu hides it): one clear state, with no
  // composer, sessions, suggestions or retry, since asking again cannot succeed.
  if (status.error instanceof ApiProblem && status.error.status === 403) {
    return (
      <div className={styles.page}>
        <PageHeader title="AI tahlilchi" />
        <PermissionDenied
          title="AI tahlilchidan foydalanishga ruxsatingiz yo‘q"
          description="Bu bo‘lim AI tahlilchi ruxsati bor rollar uchun. Ruxsat kerak bo‘lsa, administratorga murojaat qiling."
        />
      </div>
    )
  }

  return (
    <div className={styles.page}>
      <PageHeader
        title="AI tahlilchi"
        description="Har bir raqam saqlangan natijaga havola qiladi; statistik signal qoidabuzarlik isboti emas."
        actions={
          <AnalystMascot
            configured={status.data?.configured ?? true}
            run={isActive(live) ? live : (shown?.live ?? null)}
            blocks={shown?.blocks ?? []}
            evidence={evidence}
            inspected={current.block}
            onOpenEvidence={openEvidence}
          />
        }
      />
      <VisuallyHidden>
        <div role="status" aria-live="polite">
          {announce}
        </div>
      </VisuallyHidden>
      {status.data && !status.data.configured ? (
        <Notice tone="warning" live="off" title="AI tahlilchi sozlanmagan">
          Serverda ANTHROPIC_API_KEY berilmagan. Administrator kalitni server sozlamalariga yozgandan keyin savol berish mumkin bo‘ladi.
        </Notice>
      ) : null}
      {status.data?.configured && status.data.missing?.includes('ANTHROPIC_API_KEY') ? (
        <Notice tone="info" live="off" title="Yozib olingan javoblar rejimi">
          Model javoblari yozib olingan; vositalar, natijalar va tekshiruvlar haqiqiy.
        </Notice>
      ) : null}
      <div className={styles.layout} data-rail={railOpen ? 'open' : 'closed'}>
        <div className={styles.rail}>
          {railOpen ? (
            <IconButton
              icon="chevron-left"
              label="Sessiyalar ro‘yxatini yashirish"
              size="sm"
              variant="tertiary"
              aria-expanded
              onPress={() => setRailChoice(false)}
            />
          ) : (
            // folded, the rail keeps a visible name (a side tab beside the canvas, a plain button in one column)
            <Button
              className={styles.railTab}
              size="sm"
              variant="tertiary"
              iconStart="chevron-right"
              aria-label="Sessiyalar ro‘yxatini ko‘rsatish"
              aria-expanded={false}
              onPress={() => setRailChoice(true)}
            >
              Sessiyalar
            </Button>
          )}
          {railOpen ? <SessionList activeId={sessionId} /> : null}
        </div>

        {/* a named region inside the shell's one <main> (WorkspaceLayout): a nested <main> is invalid and the
            accessibility tree drops it, so the page had no main landmark at all */}
        <section className={styles.workspace} aria-label="Tahlil maydoni">
          {session.isError ? <ErrorState title="Sessiya ochilmadi" description={problemMessage(session.error)} onRetry={() => void session.refetch()} /> : null}
          {sessionId && session.isLoading ? <Skeleton lines={6} /> : null}
          <TurnNav items={items} current={shown?.key ?? ''} onPick={pickTurn} />
          {shown ? (
            <article className={styles.turn} aria-busy={shown.live ? running : undefined}>
              <header className={styles.turnHead}>
                <span className={styles.muted}>{shown.mode === 'deep' ? MODE_LABELS.deep : 'Savol'}</span>
                <h2 className={styles.turnQuestion}>{shown.question}</h2>
              </header>
              {shown.live ? <ToolRows tools={shown.live.tools} /> : null}
              <BlockActionsProvider value={{ ask: (q, sel) => void ask(q, sel), canAsk }}>
                {shown.blocks.length > 0 ? (
                  <Canvas blocks={shown.blocks} selected={current.block} onSelect={pickBlock} streaming={shown.live ? isActive(shown.live) : false} />
                ) : shown.answered && !shown.live ? (
                  <p className={styles.muted}>Bu savolga tekshiruvdan o‘tgan javob bloklari yo‘q.</p>
                ) : null}
              </BlockActionsProvider>
              {shown.live ? <RunFooter run={shown.live} /> : null}
            </article>
          ) : !session.isLoading ? (
            <section className={styles.hero} aria-label="Tahlilni boshlash">
              <EmptyState
                icon="agent"
                title="Bozor bo‘yicha savol bering"
                description="Javob grafik, jadval va manbalar bilan beriladi."
                headingLevel={2}
              />
              {askContext ? null : <Suggestions onAsk={(q) => void ask(q)} disabled={!canAsk} />}
            </section>
          ) : null}

          {askContext ? (
            <ContextChip context={askContext} onAsk={(q) => void ask(q)} disabled={!canAsk} onDismiss={() => setParams(withoutContext(params))} />
          ) : null}
          <form
            className={styles.composer}
            onSubmit={(event) => {
              event.preventDefault()
              void ask(text)
            }}
          >
            <ScopeLine state={session.data?.state} />
            <div className={styles.composerRow}>
              <TextArea
                label="Savol"
                placeholder="Masalan: uzex.uz bo‘yicha shakar narxi oxirgi oylarda qanday o‘zgardi?"
                rows={1}
                value={text}
                onChange={setText}
                isDisabled={!configured}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
                    event.preventDefault()
                    void ask(text)
                  }
                }}
              />
              <div className={styles.composerBar}>
                <SegmentedControl label="Tahlil rejimi" options={MODES} value={mode} onChange={setMode} isDisabled={running} size="sm" />
                {running ? (
                  <Button variant="danger" iconStart="close-circle" onPress={() => void stopRun()}>
                    To‘xtatish
                  </Button>
                ) : (
                  <Button type="submit" variant="ai" iconStart="send" isDisabled={!canAsk || !text.trim()}>
                    Yuborish
                  </Button>
                )}
              </div>
            </div>
            {mode === 'deep' ? <p className={styles.muted}>Muqobil izohlar va sezgirlik ham tekshiriladi; ko‘proq vaqt oladi.</p> : null}
          </form>
        </section>

        <Inspector blocks={shown?.blocks ?? []} selected={current.block} runId={shown?.runId ?? null} onClear={() => pickBlock(null)} />
      </div>
    </div>
  )
}
