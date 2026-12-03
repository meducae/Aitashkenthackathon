/**
 * Detector evaluation through the evaluation service (the only reader of the hidden truth): pooled metrics of the
 * production detectors on derived seeds of this scenario, against its matched baselines. They measure detector
 * behaviour on simulated data, never real-world cartel detection accuracy; a score is a rank, not a probability.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, ErrorState, Link, Notice, NumberField, SegmentedControl, Skeleton, Table, type TableColumn } from '../../design-system/components'
import { formatDateTime, formatNumber, formatPercent } from '../../lib/format'
import { useTerminalHref } from '../../workspace/terminal/useTerminalState'
import { useEvaluations, useStartEvaluation } from './api'
import { DETECTOR_UZ, evaluationMetrics, evaluationsFor, type PooledMetrics, type Ratio } from './model'
import { RunStatusBadge } from './parts'
import type { DetectorEvaluation } from './types'
import styles from './Simulator.module.css'

type Split = 'development' | 'test'

/** The bench tab that shows detector evaluations (SimulatorPage reads it from the page-local key `tab`). */
export const EVALUATION_TAB = 'detectors'

export function EvaluationPanel({ scenarioId, canRun }: { scenarioId: string; canRun: boolean }) {
  const href = useTerminalHref()
  const evaluations = useEvaluations()
  const start = useStartEvaluation()
  const [split, setSplit] = useState<Split>('development')
  const [runs, setRuns] = useState(3)

  if (evaluations.isError) return <ErrorState description={problemMessage(evaluations.error)} onRetry={() => void evaluations.refetch()} headingLevel={3} />
  if (!evaluations.data) return <Skeleton shape="block" height="10rem" />
  const rows = evaluationsFor(evaluations.data.items, scenarioId)
  const label = rows[0]?.label_uz
  // Without one here: the newest stored evaluation elsewhere, opened on one of its runs (every run of its scenario shows it).
  const latest = rows.length
    ? null
    : ([...evaluations.data.items]
        .filter((e) => e.status === 'succeeded' && (e.run_ids ?? []).length > 0)
        .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))[0] ?? null)

  return (
    <div className={styles.stackLg}>
      <Notice tone="warning" live="off" title="Sintetik baholash">
        {label ??
          'Virtual bozorda detektorlar xatti-harakati. Haqiqiy kartel aniqlash aniqligi emas; ball — tartib, ehtimol emas.'}
      </Notice>
      {canRun && (
        <form
          className={styles.inlineForm}
          onSubmit={(e) => {
            e.preventDefault()
            start.mutate({ scenario_id: scenarioId, split, runs })
          }}
        >
          <SegmentedControl
            label="Urug‘lar to‘plami"
            options={[
              { id: 'development', label: 'Ishlab chiqish' },
              { id: 'test', label: 'Sinov' },
            ]}
            value={split}
            onChange={setSplit}
            size="sm"
          />
          <NumberField label="Hisoblar" value={runs} onChange={(v) => setRuns(Number.isFinite(v) ? v : 1)} minValue={1} maxValue={20} />
          <Button type="submit" variant="secondary" iconStart="target" isLoading={start.isPending}>
            Detektorlarni baholash
          </Button>
          {start.isError && <p className={styles.formError}>{problemMessage(start.error)}</p>}
        </form>
      )}
      {rows.length === 0 ? (
        <div className={styles.stack}>
          <p className={styles.muted}>Bu ssenariy uchun detektor baholashi hali yo‘q.</p>
          {latest && (
            <Link href={`${href('/simulyator', { run: String(latest.run_ids[0]), origin: 'simulated' })}&tab=${EVALUATION_TAB}`} variant="standalone">
              {`Oxirgi saqlangan detektor baholashini ochish (sintetik, ${formatDateTime(String(latest.created_at))})`}
            </Link>
          )}
        </div>
      ) : (
        <EvaluationTable rows={rows} />
      )}
    </div>
  )
}

const ratio = (r: Ratio | undefined) =>
  r && r.value !== null ? `${formatPercent(r.value * 100, 0, false)} (${formatNumber(r.numerator)}/${formatNumber(r.denominator)})` : '–'

/**
 * A scenario without hidden coordination has no targets: precision and recall are undefined there, not zero (every card
 * is false by construction). Only an explicit 0 says so; an evaluation without metrics yet keeps «–».
 */
const NOT_MEASURABLE = 'o‘lchanmaydi'
const noTargets = (r: Row) => r.scenario.targets === 0
const scored = (r: Row, x: Ratio | undefined) => (noTargets(r) ? NOT_MEASURABLE : ratio(x))

/**
 * Aniqlik@5's ceiling, from the evaluation itself: each sample has five slots, so with T targets in S samples at most
 * min(T, 5S) of the 5S slots can be hits (one hidden episode per sample caps it at 20 %). Null when there is no ceiling
 * below 100 % or nothing to compute it from.
 */
function precisionCeiling(rows: Row[]): string | null {
  const r = rows.find((x) => (x.scenario.targets ?? 0) > 0 && (x.scenario.samples ?? 0) > 0 && (x.scenario.precision_at_5?.denominator ?? 0) > 0)
  if (!r) return null
  const targets = r.scenario.targets ?? 0
  const samples = r.scenario.samples ?? 1
  const slots = r.scenario.precision_at_5?.denominator ?? 1
  const ceiling = Math.min(targets, slots) / slots
  if (ceiling >= 1) return null
  const perSample = targets / samples
  return `Aniqlik@5: har namunada ${formatNumber(perSample, Number.isInteger(perSample) ? 0 : 1)} maqsad: eng ko‘pi ${formatPercent(ceiling * 100, 0, false)}.`
}

interface Row {
  e: DetectorEvaluation
  value: unknown
  scenario: PooledMetrics
  baseline: PooledMetrics
}

function EvaluationTable({ rows }: { rows: DetectorEvaluation[] }) {
  const flat: Row[] = rows.flatMap((e) => {
    const m = evaluationMetrics(e)
    return m.length ? m.map((x) => ({ e, ...x })) : [{ e, value: null, scenario: {}, baseline: {} }]
  })
  const columns: TableColumn<Row>[] = [
    { id: 'detector', header: 'Detektor', isRowHeader: true, cell: (r) => DETECTOR_UZ[r.e.detector] ?? r.e.detector },
    { id: 'status', header: 'Holat', cell: (r) => <RunStatusBadge status={r.e.status as never} /> },
    {
      id: 'split',
      header: 'To‘plam',
      cell: (r) => (
        <Badge tone="neutral" size="sm">
          {r.e.split === 'test' ? 'Sinov' : 'Ishlab chiqish'}
          {r.value !== null && r.value !== undefined ? ` · ${String(r.value)}` : ''}
        </Badge>
      ),
    },
    { id: 'targets', header: 'Yashirin maqsadlar', numeric: true, cell: (r) => (r.scenario.targets === undefined ? '–' : formatNumber(r.scenario.targets)) },
    { id: 'p5', header: 'Aniqlik@5', numeric: true, cell: (r) => scored(r, r.scenario.precision_at_5) },
    { id: 'r20', header: 'Qamrov@20', numeric: true, cell: (r) => scored(r, r.scenario.recall_at_20) },
    { id: 'ep', header: 'Hodisa aniqligi', numeric: true, cell: (r) => scored(r, r.scenario.event_precision) },
    { id: 'er', header: 'Hodisa qamrovi', numeric: true, cell: (r) => scored(r, r.scenario.event_recall) },
    {
      id: 'delay',
      header: 'Kechikish (median)',
      numeric: true,
      cell: (r) => {
        if (noTargets(r)) return NOT_MEASURABLE
        const d = r.scenario.detection_delay_days
        return d && d.median !== null ? `${formatNumber(d.median, 1)} kun (n=${formatNumber(d.n)})` : '–'
      },
    },
    { id: 'falseScen', header: 'Ssenariyda soxta kartalar', numeric: true, cell: (r) => ratio(r.scenario.false_cards) },
    { id: 'falseShock', header: 'Umumiy zarba paytida soxta', numeric: true, cell: (r) => ratio(r.scenario.false_during_common_shock) },
    { id: 'falseBase', header: 'Bazaviyda soxta kartalar', numeric: true, cell: (r) => ratio(r.baseline.false_cards) },
    { id: 'when', header: 'Yaratilgan', cell: (r) => formatDateTime(String(r.e.created_at)) },
  ]
  return (
    <>
      {precisionCeiling(flat) && <p className={styles.note}>{precisionCeiling(flat)}</p>}
      {flat.some(noTargets) && (
        <p className={styles.note}>
          Yashirin kelishuvsiz ssenariy (maqsadlar 0): aniqlik, qamrov va kechikish o‘lchanmaydi; soxta kartalar sanaladi.
        </p>
      )}
      <Table
        caption="Detektorlar: ssenariy mexanizmlari va juftlangan bazaviy hisoblarda"
        columns={columns}
        rows={flat}
        getRowId={(r) => `${r.e.id}:${String(r.value)}`}
        layout="auto"
      />
    </>
  )
}
