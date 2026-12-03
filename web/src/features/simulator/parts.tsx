/** Small building blocks shared by the simulator screen and the dashboard panel. */
import type { ReactNode } from 'react'
import type { ChartDescriptor } from '../../api/generated/contracts'
import { ResultChart } from '../../charts/ResultChart'
import { problemMessage } from '../../api/client'
import { Badge, Skeleton, type BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'
import { DataClassBadge } from '../shared/DataClassBadge'
import { factOf, formatCell, RUN_STATUS_UZ, SIM_LABEL } from './model'
import type { AnalyticResult, ResultTable, RunStatus } from './types'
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

/** The figure's name before its answer arrives, or when the answer fails or lacks it (the server's own labels). */
const FIGURE_UZ = {
  final_period_diff_pct: 'Oxirgi davrdagi narx farqi',
  per_unit_diff: 'Bir birlikka o‘rtacha farq',
  fixed_basket_diff: 'Qat’iy savat farqi (jami)',
} as const

interface FigureSource {
  data: AnalyticResult | undefined
  isError: boolean
  error: unknown
}

/** One server fact: its label, value in its unit and the interval note the server wrote, unchanged. A failed or
 * incomplete answer keeps the figure's place and says so; it never disappears silently. */
export function Figure({ source, name, signed = false }: { source: FigureSource; name: keyof typeof FIGURE_UZ; signed?: boolean }) {
  const f = factOf(source.data, name)
  const value = f && typeof f.value === 'number' ? f.value : null
  return (
    <div className={styles.fact}>
      <dt>{f?.label_uz ?? FIGURE_UZ[name]}</dt>
      <dd>
        {f ? (
          <>
            <strong className={styles.num} data-direction={signed && value ? (value > 0 ? 'up' : 'down') : undefined}>
              {signed && value !== null && value > 0 ? '+' : ''}
              {formatCell(value, { unit: f.unit ?? null } as never, f.unit === '%' ? 2 : 0)}
            </strong>
            {f.note && <span className={styles.factNote}>{f.note}</span>}
          </>
        ) : source.isError ? (
          <span className={styles.factNote}>Olinmadi: {problemMessage(source.error)}</span>
        ) : source.data ? (
          <span className={styles.factNote}>Server javobida bu ko‘rsatkich yo‘q.</span>
        ) : (
          <Skeleton shape="text" width="6rem" />
        )}
      </dd>
    </div>
  )
}
