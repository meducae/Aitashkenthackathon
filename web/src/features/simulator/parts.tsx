/** Small building blocks shared by the simulator screen and the dashboard panel. */
import type { ReactNode } from 'react'
import type { ChartDescriptor } from '../../api/generated/contracts'
import { ResultChart } from '../../charts/ResultChart'
import { Badge, type BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import { DataClassBadge } from '../shared/DataClassBadge'
import { RUN_STATUS_UZ, SIM_LABEL } from './model'
import type { ResultTable, RunStatus } from './types'
import styles from './Simulator.module.css'

/** The SIMULATION_OUTPUT label every simulation chart and panel carries: the class badge and the words, never colour alone. */
export function SimLabel({ compact = false }: { compact?: boolean }) {
  return (
    <span className={styles.simLabel}>
      <DataClassBadge value="simulation_output" size="sm" />
      {!compact && <span>{SIM_LABEL}</span>}
    </span>
  )
}

const STATUS_TONE: Record<RunStatus, BadgeTone> = {
  queued: 'neutral',
  running: 'info',
  succeeded: 'success',
  failed: 'critical',
  cancelled: 'neutral',
}

const STATUS_ICON: Record<RunStatus, IconName> = {
  queued: 'hourglass',
  running: 'pulse',
  succeeded: 'check-circle',
  failed: 'warning',
  cancelled: 'close-circle',
}

export function RunStatusBadge({ status }: { status: RunStatus }) {
  return (
    <Badge tone={STATUS_TONE[status]} icon={STATUS_ICON[status]} size="sm">
      {RUN_STATUS_UZ[status]}
    </Badge>
  )
}

/** A chart of simulation output with its label in the caption; the descriptor's title is the accessible name. */
export function SimChart({
  descriptor,
  table,
  height = 280,
  caption,
}: {
  descriptor: ChartDescriptor
  table: ResultTable
  height?: number
  caption?: ReactNode
}) {
  return (
    <figure className={styles.figure}>
      <figcaption className={styles.figcaption}>
        <span className={styles.figTitle}>{descriptor.title}</span>
        <SimLabel compact />
      </figcaption>
      <ResultChart descriptor={descriptor} table={table} height={height} />
      {caption && <p className={styles.note}>{caption}</p>}
    </figure>
  )
}
