/**
 * SSE parsing and the run reducer over a recorded stream: real_stack.sse was captured from the real API (current
 * snapshot, real tools and validation) with the recorded provider, so the events are exactly what the server sends.
 */
import { describe, expect, it } from 'vitest'
import type { ObservationDatasetOut, RunEvent } from '../../api/generated/contracts'
import recorded from './fixtures/real_stack.sse?raw'
import { blockResultIds, connectionFailed, metricDirection, reduceRun, scopeNames, startRun, turnResultIds } from './model'
import { parseSse, toRunEvent } from './sse'

async function* chunks(text: string, sizes: number[]): AsyncGenerator<string> {
  let i = 0
  let k = 0
  while (i < text.length) {
    const size = sizes[k++ % sizes.length]
    yield text.slice(i, i + size)
    i += size
  }
}

async function events(text: string, sizes = [4096]): Promise<RunEvent[]> {
  const out: RunEvent[] = []
  for await (const message of parseSse(chunks(text, sizes))) {
    const event = toRunEvent(message)
    if (event) out.push(event)
  }
  return out
}

describe('parseSse', () => {
  it('reads the recorded stream in order, whatever the chunk boundaries', async () => {
    const whole = await events(recorded, [recorded.length])
    expect(whole.map((e) => e.type)).toEqual([
      'run.started',
      'tool.started',
      'tool.finished',
      'tool.started',
      'tool.finished',
      ...Array(8).fill('block'),
      'run.finished',
    ])
    for (const sizes of [[1], [7, 3, 64], [333]]) expect(await events(recorded, sizes)).toEqual(whole)
  })

  it('skips comments, joins multi-line data and handles CRLF', async () => {
    const text = ': ping\r\n\r\nid: 1\r\nevent: run.cancelled\r\ndata: {"type":"run.cancelled",\r\ndata: "run_id":"r","reason":"user","finished_at":"2026-12-02T00:00:00Z"}\r\n\r\n'
    const [event] = await events(text, [5])
    expect(event).toMatchObject({ type: 'run.cancelled', run_id: 'r', reason: 'user' })
  })

  it('ignores unknown events and malformed data', async () => {
    const text = 'event: other\ndata: {}\n\nevent: block\ndata: {not json\n\nevent: block\ndata: {"type":"run.failed"}\n\n'
    expect(await events(text)).toEqual([])
  })
})

describe('reduceRun', () => {
  it('builds the live answer from the recorded events', async () => {
    const run = (await events(recorded)).reduce(reduceRun, startRun('savol', 'standard'))
    expect(run.status).toBe('succeeded')
    expect(run.model).toBe('claude-sonnet-5-5')
    expect(run.tools.map((t) => [t.tool, t.status])).toEqual([
      ['list_available_datasets', 'succeeded'],
      ['get_observed_price_series', 'succeeded'],
    ])
    expect(run.tools[1].rowCount).toBe(5) // weekly periods of the open window
    expect(run.blocks.map((b) => b.block.type)).toEqual([
      'summary',
      'key_metric',
      'chart',
      'finding',
      'methodology',
      'limitation',
      'evidence',
      'follow_up',
    ])
    expect(run.toolCallCount).toBe(2)
    const series = run.tools[1].resultIds[0]
    expect(turnResultIds(run.blocks.map((b) => b.block))).toEqual([series])
  })

  it('ignores events of another run and duplicate blocks', async () => {
    const all = await events(recorded)
    const run = all.reduce(reduceRun, startRun('savol', 'standard'))
    const foreign = { ...all[all.length - 1], run_id: 'other' } as RunEvent
    expect(reduceRun(run, foreign)).toBe(run)
    const block = all.find((e) => e.type === 'block') as RunEvent
    expect(reduceRun(run, block).blocks).toHaveLength(8)
  })

  it('marks a broken stream as failed and closes running tools', async () => {
    const all = await events(recorded)
    const partial = all.slice(0, 2).reduce(reduceRun, startRun('savol', 'deep'))
    expect(partial.tools[0].status).toBe('running')
    const failed = connectionFailed(partial, 'uzildi')
    expect(failed.status).toBe('failed')
    expect(failed.error).toEqual({ category: 'connection', message: 'uzildi' })
    expect(failed.tools[0].status).toBe('cancelled')
    const done = all.reduce(reduceRun, startRun('savol', 'standard'))
    expect(connectionFailed(done, 'x')).toBe(done)
  })
})

describe('blockResultIds', () => {
  it('collects refs, metric comparisons, chart and table results', () => {
    expect(
      blockResultIds({
        type: 'key_metric',
        label: 'Narx',
        ref: { result_id: 'a', path: 'column.v.last' },
        comparison: { result_id: 'b', path: 'column.v.first' },
      }),
    ).toEqual(['a', 'b'])
    expect(blockResultIds({ type: 'data_table', title: 'T', result_id: 'c', columns: ['x'] })).toEqual(['c'])
    expect(
      blockResultIds({
        type: 'economic_context',
        factors: [{ factor: 'kurs', status: 'tested', text: '...', refs: [{ result_id: 'd' }, { result_id: 'd' }] }],
      }),
    ).toEqual(['d'])
  })
})

describe('a key metric’s direction (market colours)', () => {
  it('compares the two server-resolved values and derives no number', () => {
    expect(metricDirection('11920000', '11895000')).toBe('up')
    expect(metricDirection(9.5, 10)).toBe('down')
    expect(metricDirection(3, 3)).toBe('flat')
    expect(metricDirection(null, 3)).toBeNull()
    expect(metricDirection('n/a', 3)).toBeNull()
  })
})

describe('scopeNames', () => {
  it('names the scope’s dataset and products from the catalogue and keeps a key it does not know', () => {
    const datasets = [
      { dataset_id: 'uzex_weekly_quotes', label: 'uzex.uz haftalik kotirovkalari', product_keys: [{ product_key: 'sugar~ee79ebe7', label: 'Shakar (TS-2)' }] },
    ] as unknown as ObservationDatasetOut[]
    expect(scopeNames('uzex_weekly_quotes', ['sugar~ee79ebe7', 'flour~1'], datasets)).toEqual({
      dataset: 'uzex.uz haftalik kotirovkalari',
      products: ['Shakar (TS-2)', 'flour~1'],
    })
    expect(scopeNames(null, ['sugar~ee79ebe7'], datasets)).toEqual({ dataset: null, products: ['Shakar (TS-2)'] })
    expect(scopeNames('uzex_weekly_quotes', [], undefined)).toEqual({ dataset: 'uzex_weekly_quotes', products: [] })
  })
})
