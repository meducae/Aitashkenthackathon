/**
 * /qayta-korish, the Replay mode (directive 11 §14, decision 61): one dataset's product and price type, recorded date
 * by recorded date. The frame and the selected event live in the terminal state's keys: steps, the scrubber and
 * playback replace the history entry, choosing an event pushes one. Keys the replay cannot apply are named, never
 * substituted. Historical replay only: a simulation run is not replayed here.
 */
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiProblem, problemMessage } from '../../api/client'
import { Button, Drawer, Link, Notice, PageHeader, Skeleton } from '../../design-system/components'
import { DATA_CLASS_LABELS_UZ, isDataClass } from '../shared/dataClass'
import { isServiceMissing, useReplay, type ReplayRequest } from './api'
import { annotationsOf, MarketReplayBlock, recordedDates, snapToRecorded, type ReplayLike } from './blocks'
import { ObservationLineage } from './ObservationLineage'
import { ServicePending } from './parts'
import { originMatches, readReplayKeys, type Origin, type ReplayKeys } from './replayState'
import styles from './HypothesesPage.module.css'

const ORIGIN_UZ: Record<Origin, string> = { observed: 'kuzatilgan', synthetic: 'sintetik', simulated: 'simulyatsiya' }
const REQUIRED = ['dataset_id', 'product_key', 'price_type'] as const
/** The link's required parts by name, never the parameter codes (directive 14 §15). */
const REQUIRED_UZ: Record<(typeof REQUIRED)[number], string> = {
  dataset_id: 'ma’lumotlar to‘plami',
  product_key: 'tovar',
  price_type: 'narx turi',
}

export default function ReplayPage() {
  const [params] = useSearchParams()
  const keys = useMemo(() => readReplayKeys(params), [params])
  const missing = REQUIRED.filter((k) => keys[k] === null)
  const request: ReplayRequest | null = useMemo(
    () =>
      keys.dataset_id && keys.product_key && keys.price_type && keys.origin !== 'simulated'
        ? { dataset_id: keys.dataset_id, product_key: keys.product_key, price_type: keys.price_type, from: keys.from, to: keys.to }
        : null,
    [keys],
  )
  return (
    <>
      <PageHeader
        title="Bozorni takrorlash"
        description="Saqlangan kuzatuvlar sanama-sana: simulyatsiya emas, yetishmagan narx to‘ldirilmaydi."
        meta={keys.case ? <Link href={`/tekshiruvlar/${encodeURIComponent(keys.case)}/gipotezalar`}>Tekshiruvga qaytish</Link> : undefined}
      />
      <div className={styles.page}>
        {keys.unapplied.length > 0 && <p className={styles.note}>Bu ko‘rinishda qo‘llanmagan kalitlar: {keys.unapplied.join(', ')}.</p>}
        {keys.origin === 'simulated' ? (
          <Notice tone="info" title="Takrorlash simulyatsiyani ko‘rsatmaydi">
            Bu yerda faqat saqlangan kuzatuvlar takrorlanadi; simulyatsiya yugurishi Simulyatorda ochiladi.
          </Notice>
        ) : request === null ? (
          <Notice tone="info" title="Takrorlash uchun qator tanlanmagan">
            Havolada {missing.map((k) => REQUIRED_UZ[k]).join(', ')} ko‘rsatilmagan: takrorlashni bozor hodisasidan yoki kuzatuvlar
            qatoridan oching.
          </Notice>
        ) : (
          <Replay request={request} keys={keys} />
        )}
      </div>
    </>
  )
}

function Replay({ request, keys }: { request: ReplayRequest; keys: ReplayKeys }) {
  const replayQ = useReplay(request)
  if (replayQ.isPending) return <Skeleton shape="block" height="28rem" />
  if (replayQ.error || !replayQ.data) {
    if (isServiceMissing(replayQ.error)) return <ServicePending what="Bozorni takrorlash" error={replayQ.error} onRetry={() => void replayQ.refetch()} />
    if (replayQ.error instanceof ApiProblem && replayQ.error.status === 403) {
      return (
        <Notice tone="warning" title="Bozorni takrorlash: ruxsat yo‘q">
          Takrorlash signallarni ko‘rish huquqi bilan ochiladi.
        </Notice>
      )
    }
    // A series with no stored price observations (e.g. a chart's index or a source the replay does not hold): nothing
    // to replay, which is not a failure to retry.
    if (replayQ.error instanceof ApiProblem && replayQ.error.code === 'unknown_series') {
      return (
        <Notice tone="info" title="Bu qator uchun takrorlash yo‘q" action={<Link href="/tekshiruvlar">Tekshiruvlar</Link>}>
          Takrorlash faqat saqlangan narx kuzatuvlari bo‘yicha ishlaydi: {problemMessage(replayQ.error)} Tekshiruv hodisasidagi
          “Bozorni takrorlash” havolasi kuzatuvli qatorni ochadi.
        </Notice>
      )
    }
    return (
      <Notice
        tone="critical"
        title="Takrorlash yuklanmadi"
        action={
          <Button size="sm" variant="secondary" onPress={() => void replayQ.refetch()}>
            Qayta urinish
          </Button>
        }
      >
        {problemMessage(replayQ.error)}
      </Notice>
    )
  }
  const replay = replayQ.data
  if (keys.origin && !originMatches(keys.origin, replay.data_class)) {
    return (
      <Notice tone="info" title="Manba tanlangan kelib chiqishga mos emas">
        Bu manba — {isDataClass(replay.data_class) ? DATA_CLASS_LABELS_UZ[replay.data_class] : replay.data_class}, so‘ralgani — {ORIGIN_UZ[keys.origin]}: ma’lumot sinflari
        aralashtirilmaydi.
      </Notice>
    )
  }
  return <ReplayView replay={replay} keys={keys} />
}

function ReplayView({ replay, keys }: { replay: ReplayLike; keys: ReplayKeys }) {
  const [, setParams] = useSearchParams()
  const [source, setSource] = useState<{ datasetId: string; ids: readonly string[] } | null>(null)
  const recorded = useMemo(() => recordedDates(replay), [replay])
  const annotation = useMemo(() => (keys.event ? (annotationsOf(replay, new Map()).find((a) => a.key === keys.event) ?? null) : null), [replay, keys.event])
  const entitySeries = useMemo(() => (keys.entity ? replay.series.filter((s) => s.entity_id === keys.entity).map((s) => s.series_key) : null), [replay, keys.entity])
  // An event chosen elsewhere, without a frame, opens on the recorded date it lands on.
  const frame = keys.frame ?? (annotation ? snapToRecorded(recorded, annotation.date) : null)
  const setFrame = (date: string, how: 'scrub' | 'select') =>
    setParams(
      (p) => {
        p.set('frame', date)
        return p
      },
      { replace: how === 'scrub' },
    )
  const selectEvent = (event: string, date: string) =>
    setParams((p) => {
      p.set('event', event)
      p.set('frame', date)
      return p
    })
  return (
    <>
      {keys.event && !annotation && <p className={styles.note}>Tanlangan hodisa ({keys.event}) bu takrorlashda yo‘q.</p>}
      {entitySeries && entitySeries.length === 0 && <p className={styles.note}>Tanlangan korxona ({keys.entity}) bu takrorlash qatorlarida yo‘q.</p>}
      <MarketReplayBlock
        replay={replay}
        focus={entitySeries && entitySeries.length > 0 ? entitySeries : undefined}
        frame={frame}
        onFrameChange={setFrame}
        selectedEvent={annotation ? keys.event : null}
        onSelectEvent={selectEvent}
        onOpenSource={(datasetId, ids) => setSource({ datasetId, ids })}
        height={320}
      />
      <Drawer title="Manba kuzatuvlari" isOpen={source !== null} onOpenChange={(open) => !open && setSource(null)} size="lg">
        {source && <ObservationLineage datasetId={source.datasetId} observationIds={source.ids} />}
      </Drawer>
    </>
  )
}
