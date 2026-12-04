/**
 * Region 2, observed against expected price, through the shared ObservedExpectedBlock. The observed series is drawn as
 * stored (each point opens its source row); expected is the explanation model's change over its window with its
 * prediction interval; without a defensible model the API says why and nothing expected is drawn. An economic factor
 * can be shown under the prices on its own axis.
 */
import { useMemo, useState } from 'react'
import { Select } from '../../design-system/components'
import { ObservedExpectedBlock, observedExpectedProps } from './blocks'
import type { MarketEvent, ObservedExpected } from '../../api/generated/contracts'
import { useDatasetLabels } from './api'
import { factorsOf } from './model'
import { ObservationLineage } from './ObservationLineage'
import { Region } from './parts'
import styles from './HypothesesPage.module.css'

const NO_FACTOR = '__none'

export function ObservedExpectedRegion({ event, oe }: { event: MarketEvent; oe: ObservedExpected }) {
  const [selected, setSelected] = useState<string | null>(null)
  const factors = useMemo(() => factorsOf(oe), [oe])
  const [factor, setFactor] = useState<string>(NO_FACTOR)
  const props = useMemo(() => observedExpectedProps(oe), [oe])
  // The caption names the dataset by its catalogue label (directive 14 §15); the id stays the lineage key below.
  const labels = useDatasetLabels()
  const disclosure = useMemo(
    () => (props.disclosure ? { ...props.disclosure, source: labels.get(props.disclosure.source) ?? props.disclosure.source } : null),
    [props.disclosure, labels],
  )
  const factorLine = useMemo(() => {
    if (factor === NO_FACTOR) return null
    const points = oe.factor_timeline.filter((f) => f.factor === factor)
    if (!points.length) return null
    return { label: points[0].label_uz, unit: points[0].unit, dataClass: points[0].data_class, points: points.map((p) => ({ date: p.date, value: p.value })) }
  }, [factor, oe.factor_timeline])
  const window = useMemo(() => ({ start: event.observation_start, end: event.observation_end }), [event.observation_start, event.observation_end])
  // The shown series' own source when the server names it, else the event's first.
  const datasetId = props.disclosure?.source ?? event.source_dataset_ids[0] ?? null
  return (
    <Region
      id="narx"
      no={2}
      title="Kuzatilgan va kutilgan narx"
      actions={
        factors.length > 0 ? (
          <Select
            label="Iqtisodiy omil"
            options={[{ id: NO_FACTOR, label: 'Ko‘rsatilmaydi' }, ...factors]}
            selectedKey={factor}
            onSelectionChange={(k) => setFactor(String(k))}
          />
        ) : undefined
      }
    >
      <ObservedExpectedBlock {...props} disclosure={disclosure} window={window} factor={factorLine} onSelectPoint={setSelected} selectedRef={selected} />
      {selected && datasetId ? (
        <ObservationLineage datasetId={datasetId} observationIds={[selected]} selectedId={selected} caption="Tanlangan kuzatuv" />
      ) : (
        <p className={styles.muted}>Nuqtani tanlang: kuzatuvning fayli, qatori va sha256 ochiladi.</p>
      )}
    </Region>
  )
}
