import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { problemMessage } from '../../api/client'
import { ErrorState, Section, Skeleton } from '../../design-system/components'
import { useRules } from '../uzex/api'
import type { MonitoringRule } from '../uzex/types'
import { paramsLine, useMethods, type MethodOut } from './api'
import styles from './MethodSummary.module.css'

/**
 * The detector's method in short, for the Sources page's "Detektor usuli" tab (tab id `usul`, mounted by its owner):
 * every surveillance rule and analysis method on one line with its version and thresholds, read from the API
 * (GET /surveillance/rules, GET /analysis/methods), so the text always matches the running code. Text only.
 */
export function MethodSummary() {
  const rulesQ = useRules()
  const methodsQ = useMethods()
  return (
    <div className={styles.summary}>
      <p className={styles.note}>
        Signal — tahlilchi uchun tekshiruv yo‘nalishi, qoidabuzarlik xulosasi emas. Ball — tartib, ehtimollik emas.
      </p>
      <Section level={3} title="Kuzatuv qoidalari">
        <Loaded query={rulesQ} what="Kuzatuv qoidalari">
          {(rules) => <RuleLines rules={rules} />}
        </Loaded>
      </Section>
      <Section level={3} title="Tahlil usullari">
        <Loaded query={methodsQ} what="Tahlil usullari">
          {(methods) => <MethodLines methods={methods} />}
        </Loaded>
      </Section>
    </div>
  )
}

function Loaded<T>({ query, what, children }: { query: UseQueryResult<T>; what: string; children: (data: T) => ReactNode }) {
  if (query.isPending) return <Skeleton width="100%" height="4rem" shape="block" />
  if (query.isError) {
    return (
      <ErrorState
        title={`${what} yuklanmadi`}
        description={problemMessage(query.error)}
        onRetry={() => query.refetch()}
        isRetrying={query.isFetching}
      />
    )
  }
  return <>{children(query.data)}</>
}

function RuleLines({ rules }: { rules: MonitoringRule[] }) {
  if (rules.length === 0) return <p className={styles.empty}>Qoidalar ro‘yxati bo‘sh.</p>
  const ordered = [...rules].sort((a, b) => Number(b.active) - Number(a.active))
  return (
    <ul className={styles.lines}>
      {ordered.map((r) => (
        <li key={`${r.rule_id}@${r.version}`} data-active={r.active}>
          <span className={styles.name}>{r.rule_id}</span> <span className={styles.version}>v{r.version}</span>
          {r.active ? '' : ' (nofaol)'} — {r.description_uz}
          {r.legal_basis ? <span className={styles.basis}> Asos: {r.legal_basis}.</span> : null}
          {Object.keys(r.params).length > 0 && <code className={styles.params}>{paramsLine(r.params)}</code>}
        </li>
      ))}
    </ul>
  )
}

function MethodLines({ methods }: { methods: MethodOut[] }) {
  if (methods.length === 0) return <p className={styles.empty}>Usullar ro‘yxati bo‘sh.</p>
  return (
    <ul className={styles.lines}>
      {methods.map((m) => (
        <li key={`${m.method_id}@${m.version}`}>
          <span className={styles.name}>{m.name_uz}</span> <span className={styles.version}>v{m.version}</span> —{' '}
          {m.description_uz}
          {Object.keys(m.thresholds ?? {}).length > 0 && <code className={styles.params}>{paramsLine(m.thresholds ?? {})}</code>}
        </li>
      ))}
    </ul>
  )
}
