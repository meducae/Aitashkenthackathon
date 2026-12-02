/**
 * Ingestion history: every run (file ingestions, live refreshes, re-uploads recorded as no-ops) with its outcome, and
 * a run's detail: files with sha256, record errors with their line, header drift and the schema mapping used.
 */
import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import {
  Badge,
  Button,
  DescriptionList,
  Drawer,
  EmptyState,
  Notice,
  Pagination,
  Select,
  Table,
  type TableColumn,
} from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { RUNS_PAGE_SIZE, useRun, useRuns, useSources, type IngestionRunDetail, type IngestionRunOut, type RunFilters } from './api'
import { FILE_STATUS, RUN_MODE, RUN_STATUS, driftText, labelOf, look, parseRunFilters, runSummary, shortSha, type Look } from './model'
import { queryState } from './QueryState'
import styles from './SourcesPage.module.css'

const ALL = '__all__'
type RunFile = IngestionRunDetail['files'][number]
type RunError = IngestionRunDetail['errors'][number]

function LookBadge({ l }: { l: Look }) {
  return (
    <Badge tone={l.tone} icon={l.icon} size="sm">
      {l.label}
    </Badge>
  )
}

/** Only uploads declare their own class; other files carry their source's. */
const fileColumns = (sourceClass: string | null): TableColumn<RunFile>[] => [
  { id: 'name', header: 'Fayl', isRowHeader: true, cell: (f) => f.original_name },
  { id: 'kind', header: 'Turi', cell: (f) => <code>{f.file_kind}</code> },
  { id: 'status', header: 'Holat', cell: (f) => <LookBadge l={look(FILE_STATUS, f.status)} /> },
  {
    id: 'class',
    header: 'Sinf',
    cell: (f) => (f.data_class ?? sourceClass ? <DataClassBadge value={f.data_class ?? sourceClass} size="sm" /> : '—'),
  },
  { id: 'rows', header: 'Qatorlar', numeric: true, cell: (f) => (f.row_count === null ? '—' : formatNumber(f.row_count)) },
  { id: 'sha', header: 'sha256', cell: (f) => <code title={f.sha256}>{shortSha(f.sha256)}</code> },
]

type IndexedError = RunError & { index: number }

const ERROR_COLUMNS: TableColumn<IndexedError>[] = [
  { id: 'line', header: 'Qator', cell: (e) => e.record_ref ?? 'fayl' },
  { id: 'code', header: 'Kod', cell: (e) => <code>{e.code}</code> },
  { id: 'message', header: 'Izoh', width: '45%', cell: (e) => e.message },
  { id: 'excerpt', header: 'Qiymat', cell: (e) => (e.excerpt ? <code>{e.excerpt}</code> : '—') },
]

function RunDetail({ runId }: { runId: string }) {
  const runQ = useRun(runId)
  const sourcesQ = useSources()
  const state = queryState(runQ, 'Yuklash tafsiloti')
  if (state) return state
  const run = runQ.data
  if (!run) return null
  const drift = driftText(run.drift)
  const availability = run.stats?.availability as Record<string, unknown> | undefined
  return (
    <div className={styles.stack}>
      <DescriptionList
        items={[
          { id: 'status', term: 'Holat', description: <LookBadge l={look(RUN_STATUS, run.status)} /> },
          { id: 'mode', term: 'Rejim', description: labelOf(RUN_MODE, run.mode) },
          { id: 'started', term: 'Boshlandi', description: formatDateTime(run.started_at) },
          { id: 'finished', term: 'Tugadi', description: formatDateTime(run.finished_at) },
          { id: 'who', term: 'Ishga tushirgan', description: run.triggered_by ?? 'tizim' },
          { id: 'summary', term: 'Natija', description: runSummary(run.stats) },
          ...(run.mapping
            ? [{
                id: 'mapping',
                term: 'Ustunlar moslamasi',
                description: `${run.mapping.file_kind} · v${run.mapping.version} (${run.mapping.status})`,
                note: run.mapping.expected_columns.join(', '),
              }]
            : []),
          ...(availability?.last_error ? [{ id: 'last_error', term: 'Oxirgi xato', description: String(availability.last_error) }] : []),
        ]}
      />
      {run.error?.message ? (
        <Notice tone="critical" title="Yuklash xatosi">
          {String(run.error.message)}
        </Notice>
      ) : null}
      {drift && (
        <Notice tone="warning" title="Sarlavha o‘zgargan">
          {drift}
        </Notice>
      )}
      <Table caption={`Fayllar (${formatNumber(run.files.length)})`} columns={fileColumns(sourcesQ.data?.find((s) => s.id === run.source_id)?.provenance ?? null)} rows={run.files}
             getRowId={(f) => f.id} layout="stacked" emptyMessage="Bu yuklashda fayl yo‘q." />
      <Table
        caption={`Yozuv xatolari (${formatNumber(run.error_count)})`}
        columns={ERROR_COLUMNS}
        rows={run.errors.map((e, index) => ({ ...e, index }))}
        getRowId={(e) => String(e.index)}
        layout="stacked"
        emptyMessage="Yozuv xatosi yo‘q."
      />
      {run.errors_truncated && (
        <p className={styles.muted}>
          Faqat birinchi {formatNumber(run.errors.length)} ta xato ko‘rsatilgan; jami {formatNumber(run.error_count)}.
        </p>
      )}
    </div>
  )
}

export function RunsPanel() {
  const [params, setParams] = useSearchParams()
  const parsed = parseRunFilters(params)
  const sourcesQ = useSources()
  // A source id the registry does not know is dropped once the registry is loaded, so the Select never shows a blank.
  const known = sourcesQ.data ? sourcesQ.data.some((s) => s.id === parsed.source) : true
  const filters: RunFilters = { ...parsed, source: known ? parsed.source : null }
  const runsQ = useRuns(filters)
  const openRun = params.get('run')

  const update = (change: Partial<RunFilters> & { run?: string | null }) => {
    const next = new URLSearchParams(params)
    const merged = { ...filters, offset: 0, ...change }
    for (const [key, value] of [['source', merged.source], ['status', merged.status]] as const) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    if (merged.offset) next.set('offset', String(merged.offset))
    else next.delete('offset')
    if (change.run !== undefined) {
      if (change.run) next.set('run', change.run)
      else next.delete('run')
    }
    setParams(next, { replace: true })
  }

  const names = new Map((sourcesQ.data ?? []).map((s) => [s.id, s.name]))
  const runLabel = (r: Pick<IngestionRunOut, 'source_id' | 'started_at'>) =>
    `${names.get(r.source_id) ?? r.source_id} · ${formatDateTime(r.started_at)}`
  const columns: TableColumn<IngestionRunOut>[] = [
    { id: 'started', header: 'Boshlandi', cell: (r) => formatDateTime(r.started_at) },
    { id: 'source', header: 'Manba', isRowHeader: true, cell: (r) => names.get(r.source_id) ?? r.source_id },
    { id: 'mode', header: 'Rejim', cell: (r) => labelOf(RUN_MODE, r.mode) },
    { id: 'status', header: 'Holat', cell: (r) => <LookBadge l={look(RUN_STATUS, r.status)} /> },
    { id: 'summary', header: 'Natija', width: '30%', cell: (r) => runSummary(r.stats) },
    { id: 'errors', header: 'Xatolar', numeric: true, cell: (r) => formatNumber(r.error_count) },
    {
      id: 'open',
      header: 'Tafsilot',
      label: 'Tafsilot',
      cell: (r) => (
        <Button size="sm" aria-label={`Tafsilotni ochish: ${runLabel(r)}`} onPress={() => update({ offset: filters.offset, run: r.id })}>
          Ochish
        </Button>
      ),
    },
  ]

  const filterBar = (
    <div className={styles.toolbar}>
      <Select
        label="Manba"
        options={[{ id: ALL, label: 'Barcha manbalar' }, ...(sourcesQ.data ?? []).map((s) => ({ id: s.id, label: s.name }))]}
        selectedKey={filters.source ?? ALL}
        onSelectionChange={(key) => update({ source: key === null || key === ALL ? null : String(key) })}
        className={styles.filter}
      />
      <Select
        label="Holat"
        options={[{ id: ALL, label: 'Barcha holatlar' }, ...Object.entries(RUN_STATUS).map(([id, l]) => ({ id, label: l.label }))]}
        selectedKey={filters.status ?? ALL}
        onSelectionChange={(key) => update({ status: key === null || key === ALL ? null : String(key) })}
        className={styles.filter}
      />
    </div>
  )

  const state = queryState(runsQ, 'Yuklash tarixi', 'sources.read')
  const page = runsQ.data
  const total = page?.total ?? null
  // While a new page or filter loads, the previous rows stay visible but are marked busy and cannot be paged.
  const busy = runsQ.isPlaceholderData
  const openRow = page?.items.find((r) => r.id === openRun)
  let body: ReactNode
  if (state) {
    body = state
  } else if (page && page.items.length === 0 && filters.offset > 0) {
    body = (
      <EmptyState
        icon="history"
        headingLevel={3}
        title="Bu sahifada yuklash yo‘q"
        description={`Jami ${formatNumber(total)} ta yuklash; havola ${formatNumber(filters.offset + 1)}-yozuvdan boshlanadi.`}
        action={<Button onPress={() => update({ offset: 0 })}>Birinchi sahifaga</Button>}
      />
    )
  } else {
    body = (
      <>
        <div aria-busy={busy || undefined} className={busy ? styles.busy : undefined}>
          <Table
            caption="Yuklash tarixi"
            hideCaption
            columns={columns}
            rows={page?.items ?? []}
            getRowId={(r) => r.id}
            isRowHighlighted={(r) => r.status === 'failed'}
            emptyMessage="Tanlangan manba yoki holat bo‘yicha yuklash yo‘q."
          />
        </div>
        <Pagination
          hasPrevious={!busy && filters.offset > 0}
          hasNext={!busy && total !== null && filters.offset + RUNS_PAGE_SIZE < total}
          onPrevious={() => update({ offset: Math.max(0, filters.offset - RUNS_PAGE_SIZE) })}
          onNext={() => update({ offset: filters.offset + RUNS_PAGE_SIZE })}
          summary={
            page && page.items.length
              ? `${formatNumber(filters.offset + 1)}–${formatNumber(filters.offset + page.items.length)} / ${formatNumber(total)}`
              : undefined
          }
          label="Yuklash tarixi sahifalari"
        />
      </>
    )
  }
  return (
    <div className={styles.stack}>
      {filterBar}
      {body}
      {openRun && (
        <Drawer
          title={openRow ? `Yuklash: ${runLabel(openRow)}` : 'Yuklash tafsiloti'}
          isOpen
          onOpenChange={(isOpen) => !isOpen && update({ offset: filters.offset, run: null })}
          size="lg"
        >
          <RunDetail runId={openRun} />
        </Drawer>
      )}
    </div>
  )
}
