/** Shared pieces of the workspace regions: the region frame, status badges and the loading/error states. */
import type { ReactNode } from 'react'
import { ApiProblem, problemMessage } from '../../api/client'
import { Badge, Button, Notice, Skeleton } from '../../design-system/components'
import { EVALUATION_STATUS, assessmentOf, type EvaluationStatus, type EvidenceAssessment, type StatusPresentation } from './status'
import styles from './HypothesesPage.module.css'

export function Region({ id, no, title, actions, children }: { id: string; no: number; title: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className={styles.region} id={id} aria-labelledby={`${id}-h`}>
      <div className={styles.regionHead}>
        <h2 className={styles.regionTitle} id={`${id}-h`}>
          <span className={styles.regionNo} aria-hidden="true">
            {no}
          </span>
          {title}
        </h2>
        {actions && <div className={styles.actions}>{actions}</div>}
      </div>
      {children}
    </section>
  )
}

/** A status as glyph and words (never colour alone); its meaning sentence is shown where the evaluation is opened. */
export function StatusBadge({ p, size = 'sm' }: { p: StatusPresentation; size?: 'sm' | 'md' }) {
  return (
    <Badge tone={p.tone} icon={p.icon} size={size}>
      {p.label}
    </Badge>
  )
}

/** The two dimensions side by side, always both: the process and, only when it ran, the result. */
export function StatusPair({ status, assessment }: { status: EvaluationStatus; assessment: EvidenceAssessment | null | undefined }) {
  return (
    <span className={styles.inline}>
      <StatusBadge p={EVALUATION_STATUS[status]} />
      <StatusBadge p={assessmentOf(status, assessment)} />
    </span>
  )
}

/** Loading, error (with retry and the request id) and the content, for one region's query. */
export function QueryBlock<T>({
  q,
  height = '8rem',
  label,
  children,
}: {
  q: { isPending: boolean; error: unknown; data: T | undefined; refetch: () => unknown }
  height?: string
  label: string
  children: (data: T) => ReactNode
}) {
  if (q.isPending) return <Skeleton shape="block" height={height} />
  if (q.error || q.data === undefined) {
    const status = q.error instanceof ApiProblem ? q.error.status : null
    if (status === 403) {
      return (
        <Notice tone="warning" title={`${label}: ruxsat yo‘q`}>
          Bu ma’lumot tekshiruv a’zolariga yoki barcha tekshiruvlarni ko‘rish huquqi borlarga ochiq.
        </Notice>
      )
    }
    return (
      <Notice
        tone="critical"
        title={`${label} yuklanmadi`}
        action={
          <Button size="sm" variant="secondary" onPress={() => void q.refetch()}>
            Qayta urinish
          </Button>
        }
      >
        {problemMessage(q.error)}
      </Notice>
    )
  }
  return <>{children(q.data)}</>
}

/** The default reason when the engine labels a result retrospective without saying why. */
const RETRO_DEFAULT = 'e’lon sanasi noma’lum'

/**
 * A retrospective result (directive 07): its availability was reconstructed after the fact, so its as-of date is not a
 * real-time figure. Short form for table rows; the full form names the engine's reasons.
 */
export function RetrospectiveLabel({ reasons, compact = false }: { reasons?: readonly string[]; compact?: boolean }) {
  const text = reasons && reasons.length > 0 ? reasons : [RETRO_DEFAULT]
  if (compact) {
    return (
      <Badge size="sm" tone="neutral" icon="history">
        retrospektiv
      </Badge>
    )
  }
  return (
    <Notice tone="info" title="Retrospektiv tahlil: real vaqt natijasi emas">
      {text.map((r) => `retrospektiv: ${r}`).join('; ')}. Holat sanasidagi ma’lumot o‘sha kuni hali e’lon qilinmagan bo‘lishi mumkin.
    </Notice>
  )
}
