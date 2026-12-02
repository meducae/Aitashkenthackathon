/** Tool execution rows of a streaming run: each analytical service call as the server measured it. */
import { Spinner } from '../../design-system/components'
import { Icon, type IconName } from '../../design-system/icons/Icon'
import { formatDuration, formatNumber } from '../../lib/format'
import { TOOL_STATUS_LABELS, type ToolRow, type ToolStatus } from './model'
import styles from './Analyst.module.css'

const STATUS_ICON: Record<Exclude<ToolStatus, 'running'>, IconName> = {
  succeeded: 'check-circle',
  failed: 'warning',
  rejected: 'prohibit',
  timeout: 'hourglass',
  cancelled: 'close-circle',
}

export function ToolRows({ tools }: { tools: readonly ToolRow[] }) {
  if (tools.length === 0) return null
  return (
    <ol className={styles.tools} aria-label="Tahlil vositalari">
      {tools.map((t) => (
        <li key={t.callId} className={styles.tool} data-status={t.status}>
          <span className={styles.toolIcon}>
            {t.status === 'running' ? <Spinner size={16} label={TOOL_STATUS_LABELS.running} /> : <Icon name={STATUS_ICON[t.status]} size={16} label={TOOL_STATUS_LABELS[t.status]} />}
          </span>
          <span className={styles.toolLabel}>{t.label}</span>
          <code className={styles.toolName}>{t.tool}</code>
          <span className={styles.toolMeta}>
            {t.status === 'running' ? TOOL_STATUS_LABELS.running : TOOL_STATUS_LABELS[t.status]}
            {t.durationMs !== null ? ` · ${formatDuration(t.durationMs)}` : ''}
            {t.rowCount !== null ? ` · ${formatNumber(t.rowCount)} qator` : ''}
          </span>
          {t.message ? <span className={styles.toolMessage}>{t.message}</span> : null}
        </li>
      ))}
    </ol>
  )
}
