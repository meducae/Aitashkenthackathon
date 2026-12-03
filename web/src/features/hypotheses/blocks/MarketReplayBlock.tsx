/**
 * Market replay (directive 09 §13, decision 46; directive 11 §14): the stored observations of a product's series, date
 * by recorded date, as they were known on each: the followed series up to the active date with the events known by
 * then, every series' stored price that date, and the signals, episodes and data issues known by then. Historical
 * replay, not simulation: nothing is interpolated, a missing observation stays empty, and every value links to its
 * observation rows. The frame is the terminal state's `frame` when the host passes `onFrameChange` (the map and
 * charts follow it), else the block's own. Plain data from xray-surveillance's GET /surveillance/replay; nothing
 * fetches here.
 */
import { useMemo, useState } from 'react'
import { Chart } from '../../../charts/Chart'
import { Badge, DemoBadge } from '../../../design-system/components'
import { formatDate, formatDecimalString, formatNumber } from '../../../lib/format'
import { DataClassBadge } from '../../shared/DataClassBadge'
import styles from '../HypothesesPage.module.css'
import { PRICE_TYPE_UZ } from '../model'
import { BlockHeading } from './BlockHeading'
import { annotationsOf, buildReplayCrossSection, buildReplayTimeline, focusOf, isDataIssue, recordedDates, REPLAY_LABEL, replayView, titleWithSeries, type ReplayAnnotation } from './replay'
import { ReplayController } from './ReplayController'
import type { HeadingLevel, ReplayFrameLike, ReplayLike } from './types'

export interface MarketReplayBlockProps {
  replay: ReplayLike
  /** The series the timeline follows (series keys, at most eight); by default the first ones in the server's order. */
  focus?: readonly string[]
  /**
   * The active frame, the terminal state's `frame` (an ISO date). With `onFrameChange` the block keeps no frame of its
   * own; a date without a stored observation is not honoured: the block says so and starts at the first recorded date.
   */
  frame?: string | null
  /** A step, the scrubber or playback reports 'scrub' (replace the history entry); an annotation reports 'select'. */
  onFrameChange?: (date: string, how: 'scrub' | 'select') => void
  /** The terminal state's `event` (`signal:<key>`, `episode:<key>`): its annotation is marked. */
  selectedEvent?: string | null
  /** An annotation was chosen: its event key and the recorded date it lands on, one selection (push both). */
  onSelectEvent?: (event: string, date: string) => void
  /** Opens a value's observation rows (/sources/lineage); without it the rows are named by count. */
  onOpenSource?: (datasetId: string, observationIds: readonly string[]) => void
  height?: number
  title?: string
  headingLevel?: HeadingLevel
}

const STATUS_UZ = { ongoing: 'davom etmoqda', closed: 'yopilgan' } as const
const TIER_UZ = { high: 'yuqori', medium: 'o‘rta', low: 'past', info: 'ma’lumot' } as const

export function MarketReplayBlock(props: MarketReplayBlockProps) {
  const { replay, focus, frame: requestedFrame = null, onFrameChange, selectedEvent = null, onSelectEvent, onOpenSource, height = 280, title, headingLevel } = props
  const view = useMemo(() => replayView(replay), [replay])
  const followed = useMemo(() => focusOf(view, focus), [view, focus])
  const recorded = useMemo(() => recordedDates(replay), [replay])
  const annotations = useMemo(() => annotationsOf(replay, view.labels), [replay, view])
  const controlled = onFrameChange !== undefined
  const [local, setLocal] = useState<string | null>(null)
  // A new replay (another product or window) starts on its first recorded date, stopped (the controller remounts).
  const [shown, setShown] = useState(replay)
  const [generation, setGeneration] = useState(0)
  if (shown !== replay) {
    setShown(replay)
    setLocal(null)
    setGeneration((g) => g + 1)
  }
  const requested = controlled ? requestedFrame : local
  const honoured = requested !== null && recorded.includes(requested)
  const current = honoured ? requested : (recorded[0] ?? null)
  const at = current === null ? -1 : replay.frames.findIndex((f) => f.date === current)
  const frame: ReplayFrameLike | undefined = at >= 0 ? replay.frames[at] : undefined

  const step = (date: string) => (controlled ? onFrameChange(date, 'scrub') : setLocal(date))
  const choose = (a: ReplayAnnotation, date: string) => {
    if (onSelectEvent) onSelectEvent(a.key, date)
    else if (controlled) onFrameChange(date, 'select')
    else setLocal(date)
  }

  const first = replay.date_from ?? replay.frames[0]?.date
  const lastDate = replay.date_to ?? replay.frames.at(-1)?.date
  const stored = frame ? view.values[at].size : 0
  const known = current === null ? 0 : annotations.filter((a) => a.date <= current).length
  return (
    <div className={styles.block}>
      {title && <BlockHeading level={headingLevel}>{title}</BlockHeading>}
      <p className={styles.inline}>
        <Badge size="sm" tone="neutral">
          {REPLAY_LABEL}
        </Badge>
        <DataClassBadge value={replay.data_class} size="sm" />
        {(replay.context.demo || replay.demo) && <DemoBadge />}
        <span className={styles.muted}>
          {replay.context.dataset_label ?? replay.context.dataset_id} · {replay.product_key} · {PRICE_TYPE_UZ[replay.price_type] ?? replay.price_type}
          {view.unit && ` · ${view.unit}`} · kuzatuv sanalari bo‘yicha
          {first && lastDate && ` · ${formatDate(first)} – ${formatDate(lastDate)}`}
        </span>
      </p>
      {!frame || current === null ? (
        <p className={styles.muted}>Bu oynada takrorlanadigan kun yo‘q.</p>
      ) : (
        <>
          {requested !== null && !honoured && (
            <p className={styles.note}>{formatDate(requested)} bu qatorlarda kuzatuv sanasi emas: takrorlash birinchi kuzatuv sanasidan ko‘rsatilmoqda.</p>
          )}
          <ReplayController
            key={generation}
            dates={recorded}
            current={current}
            onStep={step}
            annotations={annotations}
            selectedEvent={selectedEvent}
            onSelectAnnotation={choose}
            detail={
              frame.trading_day
                ? `${formatNumber(stored)} ta qatorda saqlangan narx`
                : `savdo bo‘lmagan kun (${formatNumber(stored)} ta qatorda shu sanaga yozilgan narx)`
            }
          />
          <Chart
            height={height}
            ariaLabel={`${REPLAY_LABEL}, ${view.unit}: ${followed.map((k) => view.labels.get(k) ?? k).join(', ')}; ${formatDate(replay.frames[0].date)} – ${formatDate(frame.date)}${known > 0 ? `; ${formatNumber(known)} ta hodisa belgilangan` : ''}. Kun qiymatlari quyidagi jadvalda.`}
            deps={[replay, followed.join('\u0001'), at, annotations]}
            build={(theme, base) => buildReplayTimeline(replay, view, followed, at, theme, base, annotations)}
          />
          <Chart
            height={Math.max(160, Math.round(height * 0.6))}
            ariaLabel={`${formatDate(frame.date)} kuni har bir qatorning saqlangan narxi, ${view.unit}. Qiymatlar quyidagi jadvalda.`}
            deps={[replay, at]}
            build={(theme, base) => buildReplayCrossSection(replay, view, at, theme, base)}
          />
          {(view.otherUnit > 0 || replay.series_total > replay.series.length) && (
            <p className={styles.note}>
              {replay.series_total > replay.series.length &&
                `Oynada ${formatNumber(replay.series_total)} ta qator bor; ${formatNumber(replay.series.length)} tasi ko‘rsatilmoqda. `}
              {view.otherUnit > 0 && `${formatNumber(view.otherUnit)} ta qator boshqa birlikda: grafikda chizilmagan, jadvalda bor.`}
            </p>
          )}
          <Known frame={frame} labels={view.labels} units={view.units} />
          <FrameTable replay={replay} frame={frame} values={view.values[at]} onOpenSource={onOpenSource} />
          {replay.limitations.length > 0 && (
            <details>
              <summary className={styles.muted}>Cheklovlar ({formatNumber(replay.limitations.length)})</summary>
              <ul className={styles.list}>
                {replay.limitations.map((l, i) => (
                  <li key={i}>{l}</li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
    </div>
  )
}

/**
 * The signals and episodes known on the active date, with the episode's figures as of that date; data issues (a scale
 * break, two prices for one series) apart, never as a rise.
 */
function Known({ frame, labels, units }: { frame: ReplayFrameLike; labels: ReadonlyMap<string, string>; units: ReadonlyMap<string, string> }) {
  const rises = frame.signals.filter((s) => !isDataIssue(s))
  const issues = frame.signals.filter(isDataIssue)
  if (frame.signals.length === 0 && frame.episodes.length === 0) return <p className={styles.muted}>Shu kungacha bu qatorlarda signal yoki epizod ma’lum emas.</p>
  return (
    <div className={styles.stack}>
      {rises.length > 0 && (
        <>
          <p className={styles.subhead}>Shu kungacha ma’lum signallar ({formatNumber(rises.length)})</p>
          <ul className={styles.list}>
            {rises.map((s) => (
              <li key={s.signal_key}>
                {titleWithSeries(s.title, labels.get(s.series_key) ?? s.series_key)} · ustuvorlik: {TIER_UZ[s.priority_tier]}
              </li>
            ))}
          </ul>
        </>
      )}
      {issues.length > 0 && (
        <>
          <p className={styles.subhead}>Ma’lumot muammolari, narx o‘sishi emas ({formatNumber(issues.length)})</p>
          <ul className={styles.list}>
            {issues.map((s) => (
              <li key={s.signal_key}>
                {titleWithSeries(s.title, labels.get(s.series_key) ?? s.series_key)}
              </li>
            ))}
          </ul>
        </>
      )}
      {frame.episodes.length > 0 && (
        <>
          <p className={styles.subhead}>Epizodlar, shu kungi holati ({formatNumber(frame.episodes.length)})</p>
          <ul className={styles.list}>
            {frame.episodes.map((e) => (
              <li key={e.episode_key}>
                {labels.get(e.series_key) ?? e.series_key} · {formatDate(e.start_date)} dan · {formatDecimalString(e.before_price, 2)} → {formatDecimalString(e.last_price, 2)}{' '}
                {units.get(e.series_key) ?? ''} ·{' '}
                {formatNumber(e.increases)} marta oshgan · jami {formatNumber(e.cumulative_pct, 1)} % · {STATUS_UZ[e.status]}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}

/** The current day's values for every series: the charts' accessible equivalent, with each value's observation rows. */
function FrameTable({
  replay,
  frame,
  values,
  onOpenSource,
}: {
  replay: ReplayLike
  frame: ReplayFrameLike
  values: ReadonlyMap<string, ReplayLike['frames'][number]['values'][number]>
  onOpenSource?: (datasetId: string, observationIds: readonly string[]) => void
}) {
  const [open, setOpen] = useState(false)
  return (
    <details open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className={styles.muted}>
        {formatDate(frame.date)} kuni qiymatlari ({formatNumber(values.size)} / {formatNumber(replay.series.length)})
      </summary>
      {open && (
        <div className={styles.frame} role="region" aria-label={`${formatDate(frame.date)} kuni qiymatlari`} tabIndex={0}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">Qator</th>
                <th scope="col" className={styles.num}>
                  Saqlangan narx
                </th>
                <th scope="col">Manba</th>
              </tr>
            </thead>
            <tbody>
              {replay.series.map((s) => {
                const v = values.get(s.series_key)
                return (
                  <tr key={s.series_key}>
                    <th scope="row">
                      {s.entity_label} · {s.spec_label}
                    </th>
                    <td className={styles.num}>
                      {v ? `${v.price} ${s.price_unit_label}` : <span className={styles.muted}>{frame.trading_day ? 'saqlangan narx yo‘q' : 'savdo yo‘q'}</span>}
                    </td>
                    <td>
                      {!v ? (
                        <span className={styles.muted}>—</span>
                      ) : onOpenSource ? (
                        <button type="button" className={styles.chip} onClick={() => onOpenSource(replay.context.dataset_id, v.observation_ids)}>
                          Manba qatori ({formatNumber(v.observation_ids.length)})
                        </button>
                      ) : (
                        <span className={styles.muted}>{formatNumber(v.observation_ids.length)} ta kuzatuv</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </details>
  )
}
