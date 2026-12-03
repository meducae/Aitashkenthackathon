/**
 * The one streaming run of this tab, kept outside React so it survives the route change from /ai-analyst to
 * /ai-analyst/:sessionId (a new session is created by the first question) and a remount of the page.
 */
import { useSyncExternalStore } from 'react'
import { ApiProblem, problemMessage } from '../../api/client'
import type { AnalystContext, ChartSelection } from '../../api/generated/openapi'
import { cancelRun } from './api'
import { type LiveRun, type Mode, connectionFailed, isActive, reduceRun, startRun } from './model'
import { streamTurn } from './sse'

interface Entry {
  sessionId: string
  run: LiveRun
  controller: AbortController
}

let current: Entry | null = null
const listeners = new Set<() => void>()

function publish(next: Entry | null) {
  current = next
  listeners.forEach((l) => l())
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** The run of this session (streaming or just finished), if this tab started it. */
export function useLiveRun(sessionId: string | undefined): LiveRun | null {
  const entry = useSyncExternalStore(subscribe, () => current)
  return entry && entry.sessionId === sessionId ? entry.run : null
}

export function anyRunActive(): boolean {
  return current !== null && isActive(current.run)
}

/** Stream one question; resolves when the run ended (succeeded, failed or cancelled). */
export async function runQuestion(
  sessionId: string,
  question: string,
  mode: Mode,
  selection?: ChartSelection,
  context?: AnalystContext | null,
): Promise<LiveRun> {
  current?.controller.abort()
  const controller = new AbortController()
  let entry: Entry = { sessionId, run: startRun(question, mode), controller }
  publish(entry)
  const update = (fn: (run: LiveRun) => LiveRun) => {
    if (current !== entry) return
    entry = { ...entry, run: fn(entry.run) }
    publish(entry)
  }
  try {
    await streamTurn(sessionId, { text: question, mode, selection: selection ?? null, state: null, context: context ?? null }, (event) => update((run) => reduceRun(run, event)), controller.signal)
    update((run) => connectionFailed(run, 'Javob oqimi yakunlanmasdan uzildi.'))
  } catch (error) {
    const aborted = error instanceof Error && error.name === 'AbortError'
    update((run) =>
      aborted
        ? { ...run, status: isActive(run) ? 'cancelled' : run.status, cancelReason: run.cancelReason ?? 'user' }
        : connectionFailed(run, problemMessage(error), error instanceof ApiProblem ? error.code : 'connection'),
    )
  }
  return entry.run
}

/** Stop the streaming run: the server cancels it and the stream ends with run.cancelled. */
export async function stopRun(): Promise<void> {
  const entry = current
  if (!entry || !isActive(entry.run)) return
  if (entry.run.runId) {
    try {
      await cancelRun(entry.run.runId)
      return
    } catch {
      /* fall through: closing the stream also cancels the run on the server */
    }
  }
  entry.controller.abort()
}

/** Forget a finished run (a new session, or after the persisted turn replaced it). */
export function clearLiveRun(sessionId?: string) {
  if (current && !isActive(current.run) && (sessionId === undefined || current.sessionId === sessionId)) publish(null)
}
