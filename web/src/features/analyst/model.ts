/**
 * The AI analyst's client model: the blocks.v1 union, the result ids a block cites, and the reducer that turns the
 * server's run events (SSE) into what the conversation shows while a run streams. Pure; no I/O.
 */
import type {
  BlockEvent,
  ObservationDatasetOut,
  RunEvent,
  ToolFinished,
  Usage,
} from '../../api/generated/contracts'

export type Block = BlockEvent['block']
export type BlockType = NonNullable<Block['type']>
export type BlockOf<K extends BlockType> = Extract<Block, { type?: K }>
export type Mode = 'standard' | 'deep'

export const BLOCK_TYPES: readonly BlockType[] = [
  'summary',
  'narrative',
  'key_metric',
  'finding',
  'chart',
  'data_table',
  'evidence',
  'methodology',
  'limitation',
  'economic_context',
  'alternative_explanation',
  'follow_up',
]

export function isBlockType(value: unknown): value is BlockType {
  return typeof value === 'string' && (BLOCK_TYPES as readonly string[]).includes(value)
}

/** Every stored result a block cites (refs, the key metric and its comparison, a chart's result, a table's result). */
export function blockResultIds(block: Block): string[] {
  const ids: (string | null | undefined)[] = []
  if ('refs' in block && block.refs) ids.push(...block.refs.map((r) => r.result_id))
  switch (block.type) {
    case 'key_metric':
      ids.push(block.ref.result_id, block.comparison?.result_id)
      break
    case 'chart':
      ids.push(block.chart.query_result_id, block.chart.benchmark_reference?.result_id)
      break
    case 'data_table':
      ids.push(block.result_id)
      break
    case 'economic_context':
      for (const factor of block.factors) ids.push(...(factor.refs ?? []).map((r) => r.result_id))
      break
    default:
      break
  }
  return [...new Set(ids.filter((id): id is string => Boolean(id)))]
}

export function turnResultIds(blocks: readonly Block[]): string[] {
  return [...new Set(blocks.flatMap(blockResultIds))]
}

// ------------------------------------------------------------------------------------------------ live run

export type RunStatus = 'connecting' | 'running' | 'succeeded' | 'failed' | 'cancelled'
export type ToolStatus = 'running' | ToolFinished['status']

export interface ToolRow {
  callId: string
  seq: number
  tool: string
  label: string
  status: ToolStatus
  durationMs: number | null
  rowCount: number | null
  resultIds: string[]
  message: string | null
}

export interface LiveRun {
  question: string
  mode: Mode
  runId: string | null
  model: string | null
  status: RunStatus
  tools: ToolRow[]
  blocks: { seq: number; block: Block }[]
  error: { category: string; message: string } | null
  cancelReason: string | null
  usage: Usage | null
  durationMs: number | null
  firstOutputMs: number | null
  toolCallCount: number | null
}

export function startRun(question: string, mode: Mode): LiveRun {
  return {
    question,
    mode,
    runId: null,
    model: null,
    status: 'connecting',
    tools: [],
    blocks: [],
    error: null,
    cancelReason: null,
    usage: null,
    durationMs: null,
    firstOutputMs: null,
    toolCallCount: null,
  }
}

export function isActive(run: LiveRun | null): boolean {
  return run !== null && (run.status === 'connecting' || run.status === 'running')
}

/** Apply one server event. Events of another run (a stale stream) are ignored. */
export function reduceRun(state: LiveRun, event: RunEvent): LiveRun {
  if (state.runId && event.run_id !== state.runId) return state
  switch (event.type) {
    case 'run.started':
      return { ...state, runId: event.run_id, model: event.model, mode: event.mode, status: 'running' }
    case 'tool.started':
      if (state.tools.some((t) => t.callId === event.call_id)) return state
      return {
        ...state,
        tools: [
          ...state.tools,
          {
            callId: event.call_id,
            seq: event.seq,
            tool: event.tool,
            label: event.label_uz,
            status: 'running',
            durationMs: null,
            rowCount: null,
            resultIds: [],
            message: null,
          },
        ],
      }
    case 'tool.finished':
      return {
        ...state,
        tools: state.tools.map((t) =>
          t.callId === event.call_id
            ? {
                ...t,
                status: event.status,
                durationMs: event.duration_ms,
                rowCount: event.row_count ?? null,
                resultIds: event.result_ids ?? [],
                message: event.message_uz ?? null,
              }
            : t,
        ),
      }
    case 'block': {
      if (state.blocks.some((b) => b.seq === event.seq)) return state
      const blocks = [...state.blocks, { seq: event.seq, block: event.block }].sort((a, b) => a.seq - b.seq)
      return { ...state, blocks }
    }
    case 'run.finished':
      return {
        ...state,
        status: 'succeeded',
        usage: event.usage,
        durationMs: event.duration_ms,
        firstOutputMs: event.time_to_first_output_ms,
        toolCallCount: event.tool_call_count,
      }
    case 'run.failed':
      return {
        ...state,
        status: 'failed',
        error: { category: event.error_category, message: event.message_uz },
        tools: closeRunning(state.tools, 'cancelled'),
      }
    case 'run.cancelled':
      return { ...state, status: 'cancelled', cancelReason: event.reason, tools: closeRunning(state.tools, 'cancelled') }
    default:
      return state
  }
}

function closeRunning(tools: ToolRow[], status: ToolStatus): ToolRow[] {
  return tools.map((t) => (t.status === 'running' ? { ...t, status } : t))
}

/** The stream broke before a terminal event (network, a refused request): the run is shown as failed. */
export function connectionFailed(state: LiveRun, message: string, category = 'connection'): LiveRun {
  if (!isActive(state)) return state
  return { ...state, status: 'failed', error: { category, message }, tools: closeRunning(state.tools, 'cancelled') }
}

// ------------------------------------------------------------------------------------------------ labels

export const EPISTEMIC_LABELS: Record<string, string> = {
  observed_fact: 'Kuzatilgan fakt',
  calculated_finding: 'Hisoblangan natija',
  plausible_interpretation: 'Ehtimoliy talqin',
  unresolved_hypothesis: 'Tekshirilmagan gipoteza',
  missing_evidence: 'Dalil yetarli emas',
}

export const FACTOR_STATUS_LABELS: Record<string, string> = {
  tested: 'Tekshirildi',
  supported: 'Tasdiqlanadi',
  unavailable: 'Ma’lumot yo‘q',
  unresolved: 'Hal qilinmagan',
  rejected: 'Rad etildi',
}

export const TOOL_STATUS_LABELS: Record<ToolStatus, string> = {
  running: 'Bajarilmoqda',
  succeeded: 'Bajarildi',
  failed: 'Xato',
  rejected: 'Rad etildi',
  timeout: 'Vaqt tugadi',
  cancelled: 'To‘xtatildi',
}

export const MODE_LABELS: Record<Mode, string> = { standard: 'Standart', deep: 'Chuqur tahlil' }

const BLOCK_NAMES: Record<BlockType, string> = {
  summary: 'Xulosa',
  narrative: 'Bayon',
  key_metric: 'Ko‘rsatkich',
  finding: 'Topilma',
  chart: 'Grafik',
  data_table: 'Jadval',
  evidence: 'Dalillar',
  methodology: 'Usul',
  limitation: 'Cheklov',
  economic_context: 'Iqtisodiy omillar',
  alternative_explanation: 'Muqobil izoh',
  follow_up: 'Keyingi savollar',
}

/** The block's own name where it has one (a metric's label, a finding's or chart's title). */
export function blockName(block: Block): string {
  const kind = block.type ? BLOCK_NAMES[block.type] : 'Blok'
  if (block.type === 'key_metric') return `${kind}: ${block.label}`
  if (block.type === 'finding' || block.type === 'data_table') return `${kind}: ${block.title}`
  if (block.type === 'chart') return `${kind}: ${block.chart.title}`
  return kind
}

/** One line (decision 56): what the server's number check establishes, and that it is not a verification. */
export const NUMBER_CHECK_NOTE = 'Matndagi raqamlar keltirilgan natijalarda borligi tekshirilgan; bu tasdiq emas.'

/** The direction of a key metric against its comparison (both server-resolved); no new number is derived or shown. */
export function metricDirection(value: unknown, comparison: unknown): 'up' | 'down' | 'flat' | null {
  const a = typeof value === 'number' ? value : typeof value === 'string' ? Number(value) : NaN
  const b = typeof comparison === 'number' ? comparison : typeof comparison === 'string' ? Number(comparison) : NaN
  if (!Number.isFinite(a) || !Number.isFinite(b)) return null
  return a > b ? 'up' : a < b ? 'down' : 'flat'
}

/** A session scope's dataset and products by their catalogue names; an id the catalogue does not name stays as it is. */
export function scopeNames(
  datasetId: string | null | undefined,
  productKeys: readonly string[],
  datasets: readonly ObservationDatasetOut[] | undefined,
): { dataset: string | null; products: string[] } {
  const own = datasets?.find((d) => d.dataset_id === datasetId)
  const product = (key: string) =>
    (own ?? datasets?.find((d) => d.product_keys.some((p) => p.product_key === key)))?.product_keys.find(
      (p) => p.product_key === key,
    )?.label || key
  return { dataset: datasetId ? (own?.label ?? datasetId) : null, products: productKeys.map(product) }
}
