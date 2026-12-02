/**
 * Compact monitoring summary for other workspace screens (the /ish home). Observed data only: the first observed
 * surveillance dataset with its data class badge and period, its ongoing increase episodes (the most recent with
 * links) and, with signals.read, the number of high-priority leads, plus a link to /monitoring. It never shows the
 * synthetic sample or simulation output, and a host must not merge it with them. Every figure comes from the API.
 */
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import { Button } from '../../design-system/components/Button'
import { Link } from '../../design-system/components/Link'
import { Skeleton } from '../../design-system/components/Skeleton'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { OBSERVED_FAMILY } from '../shared/dataClass'
import { isNoSnapshot, useDatasets, useEpisodes, useSignals } from '../uzex/api'
import type { SurveillanceDataset } from '../uzex/types'
import { episodeHref, seriesLabel } from './model'
import { AsOf } from '../shared/AsOf'
import { freshnessOf, useFreshness } from '../shared/sourcesApi'
import styles from './MonitoringSummary.module.css'

const SHOWN = 3

export interface MonitoringSummaryProps {
  /** Heading level of the summary title in the host page. */
  headingLevel?: 2 | 3
}

export function MonitoringSummary({ headingLevel = 2 }: MonitoringSummaryProps) {
  const datasetsQ = useDatasets()
  const dataset = (datasetsQ.data ?? []).find((d) => OBSERVED_FAMILY.has(d.data_class))
  const Heading = `h${headingLevel}` as const

  let body: React.ReactNode
  if (datasetsQ.isPending) {
    body = <Skeleton shape="block" height="7rem" />
  } else if (datasetsQ.isError && isNoSnapshot(datasetsQ.error)) {
    body = <p className={styles.muted}>Tahliliy snapshot hali qurilmagan: kuzatuv natijalari u qurilgach ko‘rinadi.</p>
  } else if (datasetsQ.isError) {
    body = (
      <div className={styles.inline}>
        <p className={styles.muted}>Monitoring maʼlumotlari yuklanmadi. {problemMessage(datasetsQ.error)}</p>
        <Button size="sm" variant="tertiary" onPress={() => datasetsQ.refetch()} isDisabled={datasetsQ.isFetching}>
          Qayta urinish
        </Button>
      </div>
    )
  } else if (!dataset) {
    body = <p className={styles.muted}>Kuzatilgan maʼlumotlar to‘plami hali yuklanmagan.</p>
  } else {
    body = <DatasetSummary dataset={dataset} />
  }

  return (
    <section className={styles.summary} aria-labelledby="monitoring-summary-title">
      <header className={styles.head}>
        <Heading id="monitoring-summary-title" className={styles.title}>
          Monitoring
        </Heading>
        {dataset && <DataClassBadge value={dataset.data_class} size="sm" />}
      </header>
      {body}
      <Link href="/monitoring" className={styles.more}>
        Monitoring markaziga o‘tish
      </Link>
    </section>
  )
}

function DatasetSummary({ dataset }: { dataset: SurveillanceDataset }) {
  const { can } = useAuth()
  const episodesQ = useEpisodes({ dataset_id: dataset.dataset_id, status: 'ongoing', limit: SHOWN, offset: 0 })
  const leadsQ = useSignals(can('signals.read') ? { dataset_id: dataset.dataset_id, tier: 'high', limit: 1, offset: 0 } : null)
  const freshness = freshnessOf(useFreshness().data, dataset.dataset_id)
  const stale = freshness?.status === 'stale'
  return (
    <>
      <p className={styles.inline}>
        <span className={styles.muted}>{dataset.label}</span>
        <AsOf date={dataset.coverage_end} freshness={freshness} />
      </p>
      <div className={styles.block}>
        <p className={styles.label}>
          {stale ? 'Maʼlumot oxirida ochiq qolgan epizodlar' : 'Davom etayotgan o‘sish epizodlari'}
          {episodesQ.data && <span className={styles.count}>{formatNumber(episodesQ.data.total ?? episodesQ.data.items.length)}</span>}
        </p>
        {episodesQ.isPending ? (
          <Skeleton shape="block" height="4.5rem" />
        ) : episodesQ.isError ? (
          <p className={styles.muted}>Epizodlar yuklanmadi. {problemMessage(episodesQ.error)}</p>
        ) : episodesQ.data.items.length === 0 ? (
          <p className={styles.muted}>Maʼlumot oxirida davom etayotgan o‘sish epizodi yo‘q.</p>
        ) : (
          <ul className={styles.list}>
            {episodesQ.data.items.map((e) => (
              <li key={e.id} className={styles.item}>
                <span className={styles.itemMain}>
                  <Link href={episodeHref(e, false)}>{e.entity_label}</Link>
                  <span className={styles.muted}>
                    {seriesLabel(dataset, e.product_key, e.price_type)} · {formatDate(e.start_date)} dan
                  </span>
                </span>
                <span className={styles.figure} title="R = 100 × (oxirgi narx / epizoddan oldingi narx − 1)">
                  <Link href={`${episodeHref(e, false)}#dalil`} aria-label={`R ${formatPercent(e.cumulative_pct, 2)}: manba dalillari`}>
                    {formatPercent(e.cumulative_pct, 2)}
                  </Link>
                  <AsOf date={e.end_date} freshness={freshness} />
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {can('signals.read') && (
        <p className={styles.label}>
          Ustuvor yo‘nalishlar
          {leadsQ.data ? (
            <span className={styles.count}>{formatNumber(leadsQ.data.total ?? leadsQ.data.items.length)}</span>
          ) : leadsQ.isError ? (
            <span className={styles.muted}> · yuklanmadi</span>
          ) : null}
          <span className={styles.muted}> · tartib, ehtimollik emas</span>
        </p>
      )}
    </>
  )
}
