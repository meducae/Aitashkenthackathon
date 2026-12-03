/**
 * The typed component registry of blocks.v1 (directive 02 §4): one component per block type, and nothing else is
 * rendered. Blocks arrive already validated by the server (numbers resolved from stored results, charts checked
 * against their result's columns, one data class per block). Every number shown here is read from the block or its
 * stored result; the client computes none.
 */
import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import type { ResultColumn, SourceRef, StoredResult } from '../../api/generated/contracts'
import type { ChartSelection } from '../../api/generated/openapi'
import { ResultChart } from '../../charts/ResultChart'
import { formatValue } from '../../charts/buildOption'
import { Badge, type BadgeTone, Button, CopyButton, DemoBadge, IconButton, Notice, Skeleton, Table } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { formatDate, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { useStoredResult, useStoredResults } from './api'
import { type Block, type BlockOf, type BlockType, EPISTEMIC_LABELS, FACTOR_STATUS_LABELS, blockResultIds, metricDirection } from './model'
import styles from './Analyst.module.css'

// ------------------------------------------------------------------------------------------------ context

export interface BlockActions {
  /** Ask a follow-up in the same session; `selection` names a chart point or range. */
  ask: (question: string, selection?: ChartSelection) => void
  /** False while a run streams or the analyst is not configured. */
  canAsk: boolean
}

const ActionsContext = createContext<BlockActions>({ ask: () => {}, canAsk: false })
export const BlockActionsProvider = ActionsContext.Provider

/** Set by the canvas for one block: whether the inspector shows it, and how to toggle that. */
export interface BlockInspect {
  selected: boolean
  toggle: () => void
}

const InspectContext = createContext<BlockInspect | null>(null)
export const BlockInspectProvider = InspectContext.Provider

/** Opens the block's stored results in the inspector; only blocks that cite results have it. */
function InspectButton({ block }: { block: Block }) {
  const inspect = useContext(InspectContext)
  if (!inspect || blockResultIds(block).length === 0) return null
  return (
    <IconButton
      className={styles.inspect}
      icon="document"
      label={inspect.selected ? 'Inspektorda butun javobni ko‘rsatish' : 'Dalillarini inspektorda ko‘rsatish'}
      size="sm"
      variant="tertiary"
      aria-pressed={inspect.selected}
      onPress={inspect.toggle}
    />
  )
}

/** The data class of the block's results and whether they are demo results (the server guarantees one class, and
 * demo or real, per block). */
function useBlockClass(block: Block): { provenance: string | null; demo: boolean } {
  const ids = useMemo(() => blockResultIds(block), [block])
  const queries = useStoredResults(ids)
  return { provenance: queries.find((q) => q.data)?.data?.provenance ?? null, demo: queries.some((q) => q.data?.demo) }
}

function ClassBadge({ block }: { block: Block }) {
  const { provenance, demo } = useBlockClass(block)
  return (
    <>
      {provenance ? <DataClassBadge value={provenance} size="sm" /> : null}
      {demo ? <DemoBadge size="sm" /> : null}
    </>
  )
}

function BlockFrame({ block, label, children }: { block: Block; label?: string; children: ReactNode }) {
  return (
    <section className={styles.block} data-block={block.type} aria-label={label}>
      {children}
      <div className={styles.blockMeta}>
        <ClassBadge block={block} />
        <InspectButton block={block} />
      </div>
    </section>
  )
}

// ------------------------------------------------------------------------------------------------ text blocks

function SummaryView({ block }: { block: BlockOf<'summary'> }) {
  return (
    <BlockFrame block={block} label="Xulosa">
      <p className={styles.summary}>{block.text}</p>
    </BlockFrame>
  )
}

function NarrativeView({ block }: { block: BlockOf<'narrative'> }) {
  return (
    <BlockFrame block={block}>
      <p className={styles.text}>{block.text}</p>
    </BlockFrame>
  )
}

function metricText(value: number | string | null | undefined, format: string | undefined, unit: string | null | undefined, column: ResultColumn | undefined): string {
  if (value === null || value === undefined || value === '') return '–'
  if (typeof value === 'string' && !/^-?\d+(\.\d+)?$/.test(value)) return value
  const suffix = unit ?? column?.unit ?? ''
  switch (format) {
    case 'percent':
      return `${formatNumber(value, 1)} %`
    case 'percent_points':
      return `${formatNumber(value, 1)} p.p.`
    case 'integer':
      return `${formatNumber(value, 0)}${suffix ? ` ${suffix}` : ''}`
    case 'money':
      return `${formatNumber(value, 0)} ${suffix || column?.currency || 'so‘m'}`.trim()
    default:
      return column ? formatValue(value, { ...column, unit: suffix || column.unit }) : `${formatNumber(value, 2)}${suffix ? ` ${suffix}` : ''}`
  }
}

function refColumn(result: StoredResult | undefined, path: string | null | undefined): ResultColumn | undefined {
  const match = /^(?:rows\.\d+|column)\.([^.]+)/.exec(path ?? '')
  return match ? result?.columns.find((c) => c.name === match[1]) : undefined
}

const DIRECTION_LABEL = { up: 'o‘sdi', down: 'tushdi', flat: 'o‘zgarmadi' } as const

function KeyMetricView({ block }: { block: BlockOf<'key_metric'> }) {
  const { data } = useStoredResult(block.ref.result_id)
  const column = refColumn(data, block.ref.path)
  const direction = block.comparison ? metricDirection(block.value, block.comparison_value) : null
  return (
    <BlockFrame block={block} label={block.label}>
      <div className={styles.metric}>
        <span className={styles.metricLabel}>{block.label}</span>
        <span className={styles.metricValue} data-direction={direction ?? undefined}>
          {metricText(block.value, block.format, block.unit, column)}
          {direction && direction !== 'flat' ? (
            <Icon name={direction === 'up' ? 'tick-up' : 'tick-down'} size={20} label={DIRECTION_LABEL[direction]} />
          ) : null}
        </span>
        {block.comparison ? (
          <span className={styles.metricComparison}>
            {block.comparison_label ?? 'Taqqoslash'}: {metricText(block.comparison_value, block.format, block.unit, column)}
          </span>
        ) : null}
        {block.quality_notes?.length ? (
          <ul className={styles.metricNotes} aria-label="Ma’lumot sifati">
            {block.quality_notes.map((note) => (
              <li key={note} title={note}>
                <Icon name="warning" size={16} />
                <span>{note}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </BlockFrame>
  )
}

const SIGNIFICANCE_TONE: Record<string, BadgeTone> = { info: 'neutral', notable: 'info', significant: 'warning' }

function FindingView({ block }: { block: BlockOf<'finding'> }) {
  return (
    <BlockFrame block={block} label={block.title}>
      <div className={styles.findingHead}>
        <h4 className={styles.blockTitle}>{block.title}</h4>
        <Badge tone={SIGNIFICANCE_TONE[block.significance ?? 'info']} size="sm">
          {EPISTEMIC_LABELS[block.epistemic_status] ?? block.epistemic_status}
        </Badge>
      </div>
      <p className={styles.text}>{block.text}</p>
    </BlockFrame>
  )
}

function MethodologyView({ block }: { block: BlockOf<'methodology'> }) {
  return (
    <BlockFrame block={block} label="Usul">
      <h4 className={styles.blockTitle}>Usul</h4>
      <p className={styles.text}>{block.text}</p>
      {block.method_ids?.length ? <p className={styles.muted}>{block.method_ids.join(', ')}</p> : null}
    </BlockFrame>
  )
}

const LIMITATION_TONE = { info: 'info', material: 'warning', blocking: 'critical' } as const

function LimitationView({ block }: { block: BlockOf<'limitation'> }) {
  const severity = block.severity ?? 'info'
  return (
    <section className={styles.block} data-block="limitation">
      <Notice tone={LIMITATION_TONE[severity]} live="off" title={severity === 'blocking' ? 'Tahlil uchun shart bajarilmagan' : 'Cheklov'}>
        {block.text}
        {block.missing_prerequisite ? <span className={styles.muted}> ({block.missing_prerequisite})</span> : null}
      </Notice>
    </section>
  )
}

const FACTOR_TONE: Record<string, BadgeTone> = {
  tested: 'info',
  supported: 'success',
  unavailable: 'neutral',
  unresolved: 'warning',
  rejected: 'neutral',
}

function EconomicContextView({ block }: { block: BlockOf<'economic_context'> }) {
  return (
    <BlockFrame block={block} label="Iqtisodiy omillar">
      <h4 className={styles.blockTitle}>Iqtisodiy omillar</h4>
      <ul className={styles.factors}>
        {block.factors.map((f) => (
          <li key={f.factor}>
            <span className={styles.factorName}>{f.factor}</span>
            <Badge tone={FACTOR_TONE[f.status]} size="sm">
              {FACTOR_STATUS_LABELS[f.status] ?? f.status}
            </Badge>
            <span className={styles.text}>{f.text}</span>
          </li>
        ))}
      </ul>
    </BlockFrame>
  )
}

function AlternativeExplanationView({ block }: { block: BlockOf<'alternative_explanation'> }) {
  return (
    <BlockFrame block={block} label="Muqobil izoh">
      <div className={styles.findingHead}>
        <h4 className={styles.blockTitle}>Muqobil izoh: {block.factor}</h4>
        <Badge tone={FACTOR_TONE[block.status]} size="sm">
          {FACTOR_STATUS_LABELS[block.status] ?? block.status}
        </Badge>
      </div>
      <p className={styles.text}>{block.text}</p>
    </BlockFrame>
  )
}

function FollowUpView({ block }: { block: BlockOf<'follow_up'> }) {
  const { ask, canAsk } = useContext(ActionsContext)
  return (
    <section className={styles.block} data-block="follow_up" aria-label="Keyingi savollar">
      <div className={styles.followUps}>
        {block.actions.map((action) => (
          <Button key={action.question} size="sm" variant="secondary" iconStart="arrow-right" isDisabled={!canAsk} onPress={() => ask(action.question)}>
            {action.label}
          </Button>
        ))}
      </div>
    </section>
  )
}

// ------------------------------------------------------------------------------------------------ evidence

export function SourceList({ sources }: { sources: readonly SourceRef[] }) {
  if (sources.length === 0) return null
  return (
    <ul className={styles.sources}>
      {sources.map((s, i) => (
        <li key={`${s.dataset_id}-${s.table ?? ''}-${i}`}>
          <DataClassBadge value={s.provenance} size="sm" />
          <span className={styles.sourceName}>{s.dataset_id}</span>
          {s.table ? <span className={styles.muted}>{s.table}</span> : null}
          {s.observation_count ? <span>{formatNumber(s.observation_count)} kuzatuv</span> : null}
          {s.period_start || s.period_end ? (
            <span>
              {formatDate(s.period_start)} – {formatDate(s.period_end)}
            </span>
          ) : null}
          {s.method_id ? (
            <span className={styles.muted}>
              usul {s.method_id}
              {s.method_version ? ` v${s.method_version}` : ''}
            </span>
          ) : null}
        </li>
      ))}
    </ul>
  )
}

/** A block's refs grouped by stored result, in first-cited order, with the paths each one cites. */
function refPaths(refs: readonly { result_id: string; path?: string | null }[]): [string, string[]][] {
  const out = new Map<string, string[]>()
  for (const r of refs) {
    const paths = out.get(r.result_id) ?? []
    if (r.path && !paths.includes(r.path)) paths.push(r.path)
    out.set(r.result_id, paths)
  }
  return [...out]
}

function EvidenceView({ block }: { block: BlockOf<'evidence'> }) {
  return (
    <BlockFrame block={block} label={block.title ?? 'Dalillar'}>
      <h4 className={styles.blockTitle}>{block.title ?? 'Dalillar'}</h4>
      <SourceList sources={block.sources ?? []} />
      <ul className={styles.resultIds} aria-label="Natija identifikatorlari">
        {refPaths(block.refs).map(([id, paths]) => (
          <li key={id}>
            {/* each stored result once; the fields it cites are technical paths, kept in the tooltip */}
            <code title={paths.length ? paths.join(', ') : undefined}>{id.slice(0, 8)}</code>
            <CopyButton value={id} label="Natija identifikatorini nusxalash" />
          </li>
        ))}
      </ul>
    </BlockFrame>
  )
}

// ------------------------------------------------------------------------------------------------ chart and table

const SELECTION_ACTIONS: { action: ChartSelection['action']; label: string; question: (x: string, series: string) => string }[] = [
  { action: 'explain_movement', label: 'Harakatni tushuntirish', question: (x, s) => `${x} dagi ${s} harakatini tushuntiring.` },
  { action: 'compare_previous_period', label: 'Oldingi davr bilan solishtirish', question: (x, s) => `${x} dagi ${s} qiymatini oldingi davr bilan solishtiring.` },
  { action: 'show_observations', label: 'Kuzatuvlarni ko‘rsatish', question: (x, s) => `${x} dagi ${s} qiymati qaysi kuzatuvlardan hisoblangan?` },
]

interface ChartPoint {
  x: string
  series: string
}

function pointOf(params: unknown): ChartPoint | null {
  const p = params as { name?: unknown; value?: unknown; seriesName?: unknown }
  const raw = Array.isArray(p.value) ? p.value[0] : p.name
  if (raw === undefined || raw === null || raw === '') return null
  return { x: String(raw), series: typeof p.seriesName === 'string' ? p.seriesName : '' }
}

function ChartView({ block }: { block: BlockOf<'chart'> }) {
  const chart = block.chart
  const { data, isLoading, isError } = useStoredResult(chart.query_result_id)
  const { ask, canAsk } = useContext(ActionsContext)
  const [point, setPoint] = useState<ChartPoint | null>(null)
  const table = useMemo(() => (data ? { columns: data.columns, rows: data.rows } : null), [data])
  return (
    <BlockFrame block={block} label={chart.title}>
      <figure className={styles.figure}>
        <figcaption className={styles.blockTitle}>{chart.title}</figcaption>
        {chart.description ? <p className={styles.muted}>{chart.description}</p> : null}
        {table ? (
          <ResultChart descriptor={chart} table={table} height={300} events={{ click: (params) => setPoint(pointOf(params)) }} />
        ) : isError ? (
          <Notice tone="critical" live="off">Grafik natijasini yuklab bo‘lmadi.</Notice>
        ) : isLoading ? (
          <Skeleton shape="block" height="300px" />
        ) : null}
        {point ? (
          <div className={styles.selection} role="group" aria-label="Tanlangan nuqta bo‘yicha savol">
            <span className={styles.muted}>
              Tanlandi: {point.x}
              {point.series ? ` · ${point.series}` : ''}
            </span>
            {SELECTION_ACTIONS.map((a) => (
              <Button
                key={a.action}
                size="sm"
                variant="ai"
                isDisabled={!canAsk}
                onPress={() =>
                  ask(a.question(point.x, point.series || chart.title), {
                    result_id: chart.query_result_id,
                    x: point.x,
                    series: point.series || null,
                    action: a.action,
                  })
                }
              >
                {a.label}
              </Button>
            ))}
          </div>
        ) : null}
        {chart.data_quality_notes?.length ? (
          <ul className={styles.notes} aria-label="Ma’lumot sifati">
            {chart.data_quality_notes.map((note) => (
              <li key={note}>
                <Icon name="info" size={14} /> {note}
              </li>
            ))}
          </ul>
        ) : null}
        <SourceList sources={chart.source_references ?? []} />
      </figure>
    </BlockFrame>
  )
}

const NUMERIC = new Set(['number', 'integer', 'decimal'])

function DataTableView({ block }: { block: BlockOf<'data_table'> }) {
  const { data, isLoading, isError } = useStoredResult(block.result_id)
  const view = useMemo(() => {
    if (!data) return null
    const columns = block.columns
      .map((name) => ({ name, index: data.columns.findIndex((c) => c.name === name) }))
      .filter((c) => c.index >= 0)
    let rows = data.rows.map((row, i) => ({ id: String(i), row }))
    const sortIndex = block.sort_by ? data.columns.findIndex((c) => c.name === block.sort_by) : -1
    if (sortIndex >= 0) {
      const numeric = NUMERIC.has(data.columns[sortIndex].type)
      rows = [...rows].sort((a, b) => {
        const x = a.row[sortIndex]
        const y = b.row[sortIndex]
        const cmp = numeric ? Number(x) - Number(y) : String(x).localeCompare(String(y))
        return block.sort_desc ? -cmp : cmp
      })
    }
    return { columns, rows: rows.slice(0, block.max_rows ?? 50), total: data.rows.length, result: data }
  }, [data, block])
  return (
    <BlockFrame block={block} label={block.title}>
      {view ? (
        <>
          <Table
            caption={block.title}
            columns={view.columns.map(({ name, index }) => {
              const col = view.result.columns[index]
              return {
                id: name,
                header: col.unit ? `${col.label_uz}, ${col.unit}` : col.label_uz,
                label: col.label_uz,
                numeric: NUMERIC.has(col.type),
                cell: (r: { row: unknown[] }) => formatValue(r.row[index], { ...col, unit: null }),
              }
            })}
            rows={view.rows}
            getRowId={(r) => r.id}
            stickyHeader
          />
          {view.rows.length < view.total ? (
            <p className={styles.muted}>
              {formatNumber(view.rows.length)} / {formatNumber(view.total)} qator ko‘rsatildi.
            </p>
          ) : null}
        </>
      ) : isError ? (
        <Notice tone="critical" live="off">Jadval natijasini yuklab bo‘lmadi.</Notice>
      ) : isLoading ? (
        <Skeleton shape="block" height="12rem" />
      ) : null}
    </BlockFrame>
  )
}

// ------------------------------------------------------------------------------------------------ registry

type BlockComponent<K extends BlockType> = (props: { block: BlockOf<K> }) => ReactNode

/** Exhaustive by type: a block type without a component fails typecheck. */
const BLOCK_COMPONENTS: { [K in BlockType]: BlockComponent<K> } = {
  summary: SummaryView,
  narrative: NarrativeView,
  key_metric: KeyMetricView,
  finding: FindingView,
  chart: ChartView,
  data_table: DataTableView,
  evidence: EvidenceView,
  methodology: MethodologyView,
  limitation: LimitationView,
  economic_context: EconomicContextView,
  alternative_explanation: AlternativeExplanationView,
  follow_up: FollowUpView,
}

/** Renders one validated block through the registry; an unknown type renders nothing. */
export function BlockView({ block }: { block: Block }) {
  if (!block.type || !(block.type in BLOCK_COMPONENTS)) return null
  const Component = BLOCK_COMPONENTS[block.type] as BlockComponent<BlockType>
  return <Component block={block as BlockOf<BlockType>} />
}
