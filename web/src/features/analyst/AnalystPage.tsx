/**
 * /ai-analyst: research sessions (searchable list), the conversation with streamed, validated blocks and tool
 * execution rows, the composer (standard or deep analysis, the inherited scope, stop) and the evidence panel of the
 * selected answer. The page renders only server-validated blocks; text outside blocks is never shown.
 */
import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { problemMessage } from '../../api/client'
import type { SessionState, TurnOut } from '../../api/generated/contracts'
import type { ChartSelection, Suggestion } from '../../api/generated/openapi'
import {
  Badge,
  Button,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  IconButton,
  Notice,
  PageHeader,
  SegmentedControl,
  Skeleton,
  TextArea,
  TextField,
  VisuallyHidden,
} from '../../design-system/components'
import { formatDateTime, formatDuration, formatNumber } from '../../lib/format'
import { analystKeys, useAnalystStatus, useCreateSession, useDeleteSession, useSession, useSessions, useSuggestions } from './api'
import { BlockActionsProvider, BlockView } from './blocks'
import { EvidencePanel } from './EvidencePanel'
import { clearLiveRun, runQuestion, stopRun, useLiveRun } from './liveRun'
import { type Block, type LiveRun, type Mode, MODE_LABELS, isActive, turnResultIds } from './model'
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

// ------------------------------------------------------------------------------------------------ conversation

function Answer({ blocks, selected, onSelect }: { blocks: readonly Block[]; selected: boolean; onSelect: () => void }) {
  return (
    <div className={styles.answer} data-selected={selected || undefined}>
      {blocks.map((block, i) => (
        <BlockView key={`${block.type}-${i}`} block={block} />
      ))}
      {blocks.length > 0 ? (
        <div className={styles.answerActions}>
          <Button size="sm" variant="tertiary" iconStart="document" onPress={onSelect} aria-pressed={selected}>
            Manbalar va eksport
          </Button>
        </div>
      ) : null}
    </div>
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
  if (!state) return null
  const parts: string[] = []
  if (state.dataset_id) parts.push(state.dataset_id)
  if (state.product_keys?.length) parts.push(state.product_keys.join(', '))
  if (state.market_type) parts.push(MARKET_LABELS[state.market_type] ?? state.market_type)
  if (state.period_start || state.period_end) parts.push(`${state.period_start ?? '…'} – ${state.period_end ?? '…'}`)
  if (parts.length === 0) return null
  return (
    <p className={styles.scope}>
      <span className={styles.muted}>Doira (keyingi savollar uchun):</span>{' '}
      {parts.map((p) => (
        <Badge key={p} size="sm" tone="neutral">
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

export default function AnalystPage() {
  const { sessionId } = useParams()
  const navigate = useNavigate()
  const client = useQueryClient()
  const status = useAnalystStatus()
  const session = useSession(sessionId)
  const live = useLiveRun(sessionId)
  const create = useCreateSession()
  const [text, setText] = useState('')
  const [mode, setMode] = useState<Mode>('standard')
  // The answer whose evidence the panel shows; it belongs to one session, so switching sessions resets it.
  const [selection, setSelection] = useState<{ session: string | undefined; turn: string | null }>({ session: sessionId, turn: null })
  const selectedTurn = selection.session === sessionId ? selection.turn : null
  const setSelectedTurn = useCallback((turn: string | null) => setSelection({ session: sessionId, turn }), [sessionId])
  const [announce, setAnnounce] = useState('')

  const configured = status.data?.configured ?? false
  const running = isActive(live)
  const canAsk = configured && !running

  const exchanges = useMemo(() => pairTurns(session.data?.turns ?? []), [session.data])
  // The run streamed in this tab replaces its persisted copy until the user moves on.
  const visible = live ? exchanges.filter((e) => e.answer?.run_id !== live.runId) : exchanges

  const ask = useCallback(
    async (question: string, selection?: ChartSelection) => {
      const trimmed = question.trim()
      if (!trimmed || !configured || running) return
      let id = sessionId
      if (!id) {
        const created = await create.mutateAsync()
        if (!created) return
        id = created.id
        navigate(`/ai-analyst/${id}`)
      }
      setText('')
      setSelectedTurn('live')
      setAnnounce('Tahlil boshlandi.')
      const run = await runQuestion(id, trimmed, mode, selection)
      setAnnounce(run.status === 'succeeded' ? 'Tahlil yakunlandi.' : run.status === 'cancelled' ? 'Tahlil to‘xtatildi.' : 'Tahlil xato bilan tugadi.')
      await Promise.all([
        client.invalidateQueries({ queryKey: analystKeys.session(id) }),
        client.invalidateQueries({ queryKey: ['analyst', 'sessions'] }),
        client.invalidateQueries({ queryKey: analystKeys.status }),
      ])
    },
    [client, configured, create, mode, navigate, running, sessionId, setSelectedTurn],
  )

  const selectedBlocks: readonly Block[] = useMemo(() => {
    if ((selectedTurn === 'live' || selectedTurn === null) && live) return live.blocks.map((b) => b.block)
    const found = selectedTurn ? exchanges.find((e) => e.answer?.id === selectedTurn) : [...exchanges].reverse().find((e) => e.answer?.blocks?.length)
    return found?.answer?.blocks ?? []
  }, [selectedTurn, live, exchanges])
  const selectedRunId = useMemo(() => {
    if ((selectedTurn === 'live' || selectedTurn === null) && live) return live.runId
    const found = selectedTurn ? exchanges.find((e) => e.answer?.id === selectedTurn) : [...exchanges].reverse().find((e) => e.answer?.blocks?.length)
    return found?.answer?.run_id ?? null
  }, [selectedTurn, live, exchanges])
  const evidenceIds = useMemo(() => turnResultIds(selectedBlocks), [selectedBlocks])

  return (
    <div className={styles.page}>
      <PageHeader
        title="AI tahlilchi"
        description="Savolga javob faqat tahliliy xizmatlar hisoblagan natijalardan tuziladi: har bir raqam saqlangan natijaga havola qiladi, statistik signal esa qoidabuzarlik isboti emas."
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
          Model javoblari oldindan yozib olingan stsenariydan olinmoqda (ishlab chiqish tekshiruvi). Vositalar, natijalar va tekshiruvlar haqiqiy.
        </Notice>
      ) : null}
      <div className={styles.layout}>
        <SessionList activeId={sessionId} />

        <main className={styles.conversation} aria-label="Suhbat">
          {session.isError ? <ErrorState title="Sessiya ochilmadi" description={problemMessage(session.error)} onRetry={() => void session.refetch()} /> : null}
          {sessionId && session.isLoading ? <Skeleton lines={6} /> : null}
          <BlockActionsProvider value={{ ask: (q, sel) => void ask(q, sel), canAsk }}>
            {visible.map((e) => (
              <article key={e.key} className={styles.exchange}>
                {e.question ? (
                  <p className={styles.question}>
                    <span className={styles.muted}>{e.question.mode === 'deep' ? MODE_LABELS.deep : 'Savol'}</span>
                    {e.question.text}
                  </p>
                ) : null}
                {e.answer && e.answer.blocks?.length ? (
                  <Answer blocks={e.answer.blocks} selected={selectedTurn === e.answer.id} onSelect={() => setSelectedTurn(e.answer?.id ?? null)} />
                ) : e.answer ? (
                  <p className={styles.muted}>Bu savolga tekshiruvdan o‘tgan javob bloklari yo‘q.</p>
                ) : null}
              </article>
            ))}
            {live ? (
              <article className={styles.exchange} aria-busy={running}>
                <p className={styles.question}>
                  <span className={styles.muted}>{live.mode === 'deep' ? MODE_LABELS.deep : 'Savol'}</span>
                  {live.question}
                </p>
                <ToolRows tools={live.tools} />
                <Answer blocks={live.blocks.map((b) => b.block)} selected={selectedTurn === 'live' || selectedTurn === null} onSelect={() => setSelectedTurn('live')} />
                <RunFooter run={live} />
              </article>
            ) : null}
          </BlockActionsProvider>
          {!session.isLoading && visible.length === 0 && !live ? (
            <>
              <EmptyState
                icon="agent"
                title="Bozor bo‘yicha savol bering"
                description="Tahlilchi mavjud to‘plamlardan vositalar orqali hisoblaydi va javobni grafik, jadval va manbalar bilan beradi."
                headingLevel={2}
              />
              <Suggestions onAsk={(q) => void ask(q)} disabled={!canAsk} />
            </>
          ) : null}

          <form
            className={styles.composer}
            onSubmit={(event) => {
              event.preventDefault()
              void ask(text)
            }}
          >
            <ScopeLine state={session.data?.state} />
            <TextArea
              label="Savol"
              placeholder="Masalan: uzex.uz bo‘yicha shakar narxi oxirgi oylarda qanday o‘zgardi?"
              rows={3}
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
            {mode === 'deep' ? <p className={styles.muted}>Chuqur tahlil qamrov, nazorat guruhi, muqobil izohlar, sezgirlik va cheklovlarni bosqichma-bosqich tekshiradi; ko‘proq vaqt oladi.</p> : null}
          </form>
        </main>

        <aside className={styles.evidencePanel} aria-label="Dalillar va manbalar">
          <h2 className={styles.panelTitle}>Dalillar va manbalar</h2>
          <p className={styles.muted}>
            Raqamlar tekshiruvi: matndagi har bir raqam keltirilgan natijalarda, yozilgan aniqlikda borligi tekshiriladi.
            Bu moslik tekshiruvi, tasdiq emas: raqam qaysi sotuvchi yoki davrga tegishli ekanini quyidagi dalillardan
            tekshiring.
          </p>
          <EvidencePanel resultIds={evidenceIds} runId={selectedRunId} />
        </aside>
      </div>
    </div>
  )
}
