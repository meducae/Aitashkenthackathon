/** Shared pieces of the workspace regions: the region frame, status badges and the loading/error states. */
import type { ReactNode } from 'react'
import { ApiProblem, problemMessage } from '../../api/client'
import { isServiceMissing, useDatasetLabels } from './api'
import { formatNumber } from '../../lib/format'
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
    if (isServiceMissing(q.error)) return <ServicePending what={label} error={q.error} onRetry={() => void q.refetch()} />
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

/**
 * The interim state of a region or action whose endpoint this server does not have yet (the hypotheses API is
 * deployed in steps): a plain note instead of the raw "Not Found", with the request id to quote, and nothing computed
 * or guessed in its place. A region offers a retry; an action says that nothing was saved.
 */
export function ServicePending({ what, error, action = false, onRetry }: { what: string; error?: unknown; action?: boolean; onRetry?: () => void }) {
  const requestId = error instanceof ApiProblem && error.requestId ? error.requestId.slice(0, 8) : null
  return (
    <Notice
      tone="info"
      title={`${what}: xizmat hali ulanmagan`}
      action={
        onRetry ? (
          <Button size="sm" variant="secondary" onPress={onRetry}>
            Qayta urinish
          </Button>
        ) : undefined
      }
    >
      {action
        ? 'Bu amalning xizmati serverda hali ishga tushirilmagan: hech narsa saqlanmadi va hisoblanmadi.'
        : 'Bu bo‘limning xizmati serverda hali ishga tushirilmagan: uning o‘rnida hech qanday natija hisoblanmaydi va taxmin qilinmaydi.'}
      {requestId && ` (so‘rov: ${requestId})`}
    </Notice>
  )
}

/** A failed action's notice: the interim note when its endpoint is not deployed yet, else the problem with its request id. */
export function ProblemNotice({ error, title, infoCodes = [] }: { error: unknown; title: string; infoCodes?: readonly string[] }) {
  if (isServiceMissing(error)) return <ServicePending what={title} error={error} action />
  const info = error instanceof ApiProblem && infoCodes.includes(error.code)
  return (
    <Notice tone={info ? 'info' : 'critical'} title={title}>
      {problemMessage(error)}
    </Notice>
  )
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
      Holat sanasida bu ma’lumot hali e’lon qilinmagan bo‘lishi mumkin.
      <details>
        <summary>Sabablar ({formatNumber(text.length)})</summary>
        <ul className={styles.list}>
          {text.map((r, i) => (
            <li key={i}>{r}</li>
          ))}
        </ul>
      </details>
    </Notice>
  )
}

/**
 * A dataset by its catalogue label with the id as a tooltip (directive 14 §15: a reference names its dataset). Until
 * the catalogue answers, or when it is refused, the id itself is shown as the reference.
 */
export function DatasetName({ id }: { id: string }) {
  const label = useDatasetLabels().get(id)
  return label ? <span title={id}>{label}</span> : <code className={styles.code}>{id}</code>
}
