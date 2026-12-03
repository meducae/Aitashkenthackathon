import { problemMessage } from '../../api/client'
import { Button, Drawer } from '../../design-system/components'
import { Kpi } from '../../design-system/layout'
import { formatDate } from '../../lib/format'
import { STRIP_KINDS, stripNumbers, subjectOf, trendOf, useHighlights, type HighlightKind, type ShownNumber } from './api'
import { EvidenceView } from './EvidenceView'
import styles from './ProvenKpis.module.css'

export interface ProvenKpisProps {
  /** Which figures, in order; default: the headline change, the CBU base rate, the USD rate, one more weekly quote. */
  kinds?: readonly HighlightKind[]
  /** At most this many cells (the host strip holds its own cells beside these). */
  limit?: number
}

/**
 * Current figures with their proof, as cells for a KpiStrip (decision 50: the /monitoring command centre). Each value
 * is the public API's `shown` string over the current snapshot, printed as given; "Isbot" opens that figure's evidence
 * in a drawer without leaving the page. Only current figures are shown: a stale one is left out, never guessed or
 * labelled into a strip of current figures. Returns cells only (no frame, no heading).
 */
export function ProvenKpis({ kinds = STRIP_KINDS, limit = 3 }: ProvenKpisProps) {
  const q = useHighlights()
  if (q.isPending) {
    return (
      <>
        {Array.from({ length: limit }, (_, i) => (
          <Kpi key={i} label="Ko‘rsatkich" status="loading" />
        ))}
      </>
    )
  }
  if (q.isError) {
    return (
      <Kpi
        label="Joriy ko‘rsatkichlar"
        status="unavailable"
        unavailableText={`Ko‘rsatkichlar yuklanmadi: ${problemMessage(q.error)}`}
      />
    )
  }
  return (
    <>
      {stripNumbers(q.data, kinds, limit).map((item) => (
        <ProvenKpi key={item.number_id} item={item} />
      ))}
    </>
  )
}

function ProvenKpi({ item }: { item: ShownNumber }) {
  const subject = subjectOf(item)
  return (
    <Kpi
      label={subject}
      value={item.shown}
      trend={trendOf(item)}
      meta={
        <span className={styles.meta}>
          <span>
            {item.data_class_label}
            {item.as_of ? ` · holati ${formatDate(item.as_of)}` : ''}
          </span>
          <Drawer
            title={`Isbot: ${subject}`}
            size="lg"
            trigger={
              <Button variant="tertiary" size="sm" aria-label={`Isbot: ${subject}`}>
                Isbot
              </Button>
            }
          >
            <EvidenceView numberId={item.number_id} />
          </Drawer>
        </span>
      }
    />
  )
}
