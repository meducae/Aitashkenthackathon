/**
 * Server-sent events over a POST response body (EventSource cannot POST or send the CSRF header). Parses the
 * text/event-stream format: `field: value` lines, a blank line ends an event, `:` lines are keep-alive comments.
 */
import { rawFetch } from '../../api/client'
import type { RunEvent } from '../../api/generated/contracts'
import type { TurnCreate } from '../../api/generated/openapi'

export interface SseMessage {
  id: string | null
  event: string
  data: string
}

const RUN_EVENTS = new Set(['run.started', 'tool.started', 'tool.finished', 'block', 'run.finished', 'run.failed', 'run.cancelled'])

/** Parse an event-stream from chunks of text (any split, including inside a line). */
export async function* parseSse(chunks: AsyncIterable<string>): AsyncGenerator<SseMessage> {
  let buffer = ''
  let id: string | null = null
  let event = 'message'
  let data: string[] = []
  const line = function* (raw: string): Generator<SseMessage> {
    const text = raw.endsWith('\r') ? raw.slice(0, -1) : raw
    if (text === '') {
      if (data.length > 0) yield { id, event, data: data.join('\n') }
      event = 'message'
      data = []
      return
    }
    if (text.startsWith(':')) return
    const colon = text.indexOf(':')
    const field = colon < 0 ? text : text.slice(0, colon)
    let value = colon < 0 ? '' : text.slice(colon + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'data') data.push(value)
    else if (field === 'event') event = value
    else if (field === 'id') id = value
  }
  for await (const chunk of chunks) {
    buffer += chunk
    let newline = buffer.indexOf('\n')
    while (newline >= 0) {
      yield* line(buffer.slice(0, newline))
      buffer = buffer.slice(newline + 1)
      newline = buffer.indexOf('\n')
    }
  }
  if (buffer) yield* line(buffer)
  yield* line('')
}

export async function* decodeBody(body: ReadableStream<Uint8Array>): AsyncGenerator<string> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      yield decoder.decode(value, { stream: true })
    }
    const rest = decoder.decode()
    if (rest) yield rest
  } finally {
    reader.releaseLock()
  }
}

/** A run event from one SSE message, or null for anything this client does not know. */
export function toRunEvent(message: SseMessage): RunEvent | null {
  if (!RUN_EVENTS.has(message.event)) return null
  try {
    const parsed = JSON.parse(message.data) as RunEvent
    return parsed.type === message.event ? parsed : null
  } catch {
    return null
  }
}

/** Ask a question in a session and stream the run's events to `onEvent` until the run ends or `signal` aborts. */
export async function streamTurn(
  sessionId: string,
  body: TurnCreate,
  onEvent: (event: RunEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await rawFetch(`/api/v1/analyst/sessions/${encodeURIComponent(sessionId)}/turns`, {
    method: 'POST',
    body: JSON.stringify(body),
    headers: { Accept: 'text/event-stream' },
    signal,
  })
  if (!response.body) throw new Error('Server javob oqimini qaytarmadi.')
  for await (const message of parseSse(decodeBody(response.body))) {
    const event = toRunEvent(message)
    if (event) onEvent(event)
  }
}
