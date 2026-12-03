/** The selection a view handed over (directive 11 §17), as the server resolved it: what the question is about, its
 * data class and demo badge, and the questions offered for it. A selection that does not resolve is said so. */
import type { AnalystContext } from '../../api/generated/openapi'
import { problemMessage } from '../../api/client'
import { Button, DemoBadge, IconButton, Notice, Skeleton } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { DataClassBadge } from '../shared/DataClassBadge'
import { useResolvedContext } from './api'
import styles from './ContextChip.module.css'

interface ContextChipProps {
  context: AnalystContext
  onAsk: (question: string) => void
  /** No question can be asked now (a run is active, or the analyst is not configured). */
  disabled: boolean
  onDismiss: () => void
}

export function ContextChip({ context, onAsk, disabled, onDismiss }: ContextChipProps) {
  const resolved = useResolvedContext(context)
  if (resolved.isPending) return <Skeleton shape="text" lines={1} />
  if (resolved.isError) {
    return (
      <Notice
        tone="warning"
        title="Tanlov tekshiruvdan o‘tmadi"
        action={<IconButton icon="close" label="Tanlovni olib tashlash" size="sm" onPress={onDismiss} />}
      >
        {problemMessage(resolved.error)}
      </Notice>
    )
  }
  const { title_uz, items, data_class, demo, questions = [] } = resolved.data
  return (
    <section className={styles.chip} aria-label="Savol konteksti">
      <div className={styles.head}>
        <Icon name="crosshair" size={16} />
        <strong className={styles.title}>{title_uz}</strong>
        <DataClassBadge value={data_class} size="sm" />
        {demo ? <DemoBadge size="sm" /> : null}
        <IconButton icon="close" label="Tanlovni olib tashlash" size="sm" onPress={onDismiss} />
      </div>
      <dl className={styles.items}>
        {items
          .filter((item) => item.key !== 'product_key' && item.key !== 'entity')
          .map((item) => (
            <div key={item.key} className={styles.item}>
              <dt>{item.label_uz}</dt>
              <dd>{item.value}</dd>
            </div>
          ))}
      </dl>
      {questions.length ? (
        <div className={styles.questions}>
          {questions.map((question) => (
            <Button key={question} variant="secondary" size="sm" isDisabled={disabled} onPress={() => onAsk(question)}>
              {question}
            </Button>
          ))}
        </div>
      ) : null}
    </section>
  )
}
