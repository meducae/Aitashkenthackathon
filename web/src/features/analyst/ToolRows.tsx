/**
 * The run's activity timeline (directive 15 §18): every analytical service the run called, as the server measured it,
 * in a compact list that folds to one line. The heading names the phase the run is in now (activity.ts); each step
 * shows its phase, its own label, the service, its state and time, the rows it returned and the datasets they come
 * from, and a recoverable error in the service's own words. Nothing is estimated and no model reasoning is shown.
 */
import { useMemo } from 'react'
import { Disclosure, Spinner } from '../../design-system/components'
import { Icon, type IconName } from '../../design-system/icons/Icon'
import { formatDuration, formatNumber } from '../../lib/format'
import { PHASE_LABELS, runPhase, toolPhase } from './activity'
import { useStoredResults } from './api'
import { type LiveRun, TOOL_STATUS_LABELS, type ToolRow, type ToolStatus, isActive } from './model'
import styles from './Analyst.module.css'

const STATUS_ICON: Record<Exclude<ToolStatus, 'running'>, IconName> = {
  succeeded: 'check-circle',
  failed: 'warning',
  rejected: 'prohibit',
  timeout: 'hourglass',
  cancelled: 'close-circle',
}

const FAILED: ReadonlySet<ToolStatus> = new Set(['failed', 'timeout', 'rejected'])

function Sources({ ids }: { ids: readonly string[] }) {
  const results = useStoredResults(ids)
  const labels = [...new Set(results.flatMap((r) => (r.data ? [r.data.dataset_label || r.data.dataset_id] : [])))]
  if (labels.length === 0) return null
  return <span className={styles.toolSource}>Manba: {labels.join(', ')}</span>
}

function Step({ t }: { t: ToolRow }) {
  return (
    <li className={styles.tool} data-status={t.status}>
      <span className={styles.toolIcon}>
        {t.status === 'running' ? <Spinner size={16} label={TOOL_STATUS_LABELS.running} /> : <Icon name={STATUS_ICON[t.status]} size={16} label={TOOL_STATUS_LABELS[t.status]} />}
      </span>
      <span className={styles.toolLabel}>
        <span className={styles.toolPhase}>{PHASE_LABELS[toolPhase(t.tool)]}</span> · {t.label}
      </span>
      <span className={styles.toolMeta}>
        {t.status === 'running' ? TOOL_STATUS_LABELS.running : TOOL_STATUS_LABELS[t.status]}
        {t.durationMs !== null ? ` · ${formatDuration(t.durationMs)}` : ''}
        {t.rowCount !== null ? ` · ${formatNumber(t.rowCount)} qator` : ''}
      </span>
      <code className={styles.toolName}>{t.tool}</code>
      {t.resultIds.length > 0 ? <Sources ids={t.resultIds} /> : null}
      {t.message ? <span className={styles.toolMessage}>{t.message}</span> : null}
    </li>
  )
}

export function ToolRows({ run }: { run: LiveRun }) {
  const phase = runPhase(run)
  const active = isActive(run)
  const summary = useMemo(() => {
    const ms = run.tools.reduce((sum, t) => sum + (t.durationMs ?? 0), 0)
    const failed = run.tools.filter((t) => FAILED.has(t.status)).length
    return [
      `${formatNumber(run.tools.length)} ta amal`,
      ms > 0 ? formatDuration(ms) : null,
      failed > 0 ? `${formatNumber(failed)} tasi xato bilan` : null,
    ]
      .filter(Boolean)
      .join(' · ')
  }, [run.tools])
  if (run.tools.length === 0 && !active) return null
  // the run's one live status: the request on its way, the phase it is in, empty once it ended (RunFooter then reports)
  const status = !active
    ? ''
    : run.status === 'connecting'
      ? 'So‘rov yuborilmoqda…'
      : phase
        ? `${PHASE_LABELS[phase]}…`
        : `Tahlil davom etmoqda${run.model ? ` (${run.model})` : ''}…`
  return (
    <div className={styles.activity}>
      <p className={styles.activityPhase} role="status">
        {status}
      </p>
      {run.tools.length > 0 ? (
        // open for the run on the canvas, however fast it finished; the analyst folds it to the heading line
        <Disclosure title={`Bajarilgan amallar: ${summary}`} defaultExpanded headingLevel={3}>
          <ol className={styles.tools} aria-label="Tahlil vositalari">
            {run.tools.map((t) => (
              <Step key={t.callId} t={t} />
            ))}
          </ol>
        </Disclosure>
      ) : null}
    </div>
  )
}
