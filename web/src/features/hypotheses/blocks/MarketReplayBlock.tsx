/**
 * Market replay (directive 09 §13, decision 46): the stored observations of a product's series, day by day, as they
 * were known on each day: the followed series up to the current day, every series' stored price that day, and the
 * signals and episodes known by then. Historical replay, not simulation: nothing is interpolated, a missing
 * observation stays empty, and every value links to its observation rows. Under reduced motion there is no autoplay;
 * the day is stepped by hand. Plain data from xray-surveillance's GET /surveillance/replay; nothing fetches here.
 */
import { useEffect, useId, useMemo, useState } from 'react'
import { Chart } from '../../../charts/Chart'
import { Badge, Button, IconButton } from '../../../design-system/components'
import { useReducedMotion } from '../../../design-system/motion'
import { formatDate, formatNumber } from '../../../lib/format'
import { DataClassBadge } from '../../shared/DataClassBadge'
import styles from '../HypothesesPage.module.css'
import { BlockHeading } from './BlockHeading'
import { buildReplayCrossSection, buildReplayTimeline, focusOf, REPLAY_LABEL, REPLAY_STEP_MS, replayView } from './replay'
import type { HeadingLevel, ReplayFrameLike, ReplayLike } from './types'

export interface MarketReplayBlockProps {
  replay: ReplayLike
  /** The series the timeline follows (series keys, at most eight); by default the first ones in the server's order. */
  focus?: readonly string[]
  /** Opens a value's observation rows (/sources/lineage); without it the rows are named by count. */
  onOpenSource?: (datasetId: string, observationIds: readonly string[]) => void
  height?: number
  title?: string
  headingLevel?: HeadingLevel
}

const STATUS_UZ = { ongoing: 'davom etmoqda', closed: 'yopilgan' } as const
const TIER_UZ = { high: 'yuqori', medium: 'o‘rta', low: 'past', info: 'ma’lumot' } as const

export function MarketReplayBlock({ replay, focus, onOpenSource, height = 280, title, headingLevel }: MarketReplayBlockProps) {
  const view = useMemo(() => replayView(replay), [replay])
  const followed = useMemo(() => focusOf(view, focus), [view, focus])
  const reduced = useReducedMotion()
  const sliderId = useId()
  const last = replay.frames.length - 1
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  // A new replay (another product or window) starts on its first day, stopped.
  const [shown, setShown] = useState(replay)
  if (shown !== replay) {
    setShown(replay)
    setIndex(0)
    setPlaying(false)
  }
  const at = Math.min(index, Math.max(last, 0))
  const atEnd = at >= last
  // Playback ends for good on the last day or under reduced motion: stepping back afterwards never resumes it.
  if (playing && (atEnd || reduced)) setPlaying(false)
  const running = playing && !reduced && !atEnd

  useEffect(() => {
    if (!running) return undefined
    const timer = window.setTimeout(() => setIndex((i) => Math.min(i + 1, last)), REPLAY_STEP_MS)
    return () => window.clearTimeout(timer)
  }, [running, at, last])

  const frame: ReplayFrameLike | undefined = replay.frames[at]
  const stored = frame ? view.values[at].size : 0
  // A manual step stops playback.
  const go = (i: number) => {
    setPlaying(false)
    setIndex(Math.max(0, Math.min(i, last)))
  }

  return (
    <div className={styles.block}>
      {title && <BlockHeading level={headingLevel}>{title}</BlockHeading>}
      <p className={styles.inline}>
        <Badge size="sm" tone="neutral">
          {REPLAY_LABEL}
        </Badge>
        <DataClassBadge value={replay.data_class} size="sm" />
        <span className={styles.muted}>
          {replay.product_key} · {replay.price_type}
        </span>
      </p>
      {!frame ? (
        <p className={styles.muted}>Bu oynada takrorlanadigan kun yo‘q.</p>
      ) : (
        <>
          <div className={styles.replayControls}>
            <Button size="sm" variant="tertiary" onPress={() => go(0)} isDisabled={at === 0}>
              Boshiga
            </Button>
            <IconButton size="sm" variant="secondary" icon="chevron-left" label="Oldingi kun" onPress={() => go(at - 1)} isDisabled={at === 0} />
            {!reduced && (
              <Button
                size="sm"
                variant="secondary"
                onPress={() => {
                  if (running) setPlaying(false)
                  else {
                    if (atEnd) setIndex(0)
                    setPlaying(true)
                  }
                }}
              >
                {running ? 'To‘xtatish' : 'Ijro etish'}
              </Button>
            )}
            <IconButton size="sm" variant="secondary" icon="chevron-right" label="Keyingi kun" onPress={() => go(at + 1)} isDisabled={atEnd} />
            <label className={styles.replaySliderLabel} htmlFor={sliderId}>
              Kun
            </label>
            <input
              id={sliderId}
              className={styles.replaySlider}
              type="range"
              min={0}
              max={Math.max(last, 0)}
              step={1}
              value={at}
              aria-valuetext={formatDate(frame.date)}
              onChange={(e) => go(Number(e.target.value))}
            />
          </div>
          {reduced && <p className={styles.note}>Harakatni kamaytirish yoqilgan: avtomatik ijro o‘chirilgan, kunlarni qadam-baqadam ko‘ring.</p>}
          <p className={styles.text} aria-live={running ? 'off' : 'polite'}>
            <strong>{formatDate(frame.date)}</strong> · {formatNumber(at + 1)} / {formatNumber(last + 1)} kun ·{' '}
            {frame.trading_day ? `${formatNumber(stored)} ta qatorda saqlangan narx` : 'savdo bo‘lmagan kun'}
            {!frame.trading_day && stored > 0 && ` (${formatNumber(stored)} ta qatorda shu sanaga yozilgan narx)`}
          </p>
          <Chart
            height={height}
            ariaLabel={`${REPLAY_LABEL}, ${view.unit}: ${followed.map((k) => view.labels.get(k) ?? k).join(', ')}; ${formatDate(replay.frames[0].date)} – ${formatDate(frame.date)}. Kun qiymatlari quyidagi jadvalda.`}
            deps={[replay, followed.join('\u0001'), at]}
            build={(theme, base) => buildReplayTimeline(replay, view, followed, at, theme, base)}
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

/** The signals and episodes known on the current day, with the episode's figures as of that day. */
function Known({ frame, labels, units }: { frame: ReplayFrameLike; labels: ReadonlyMap<string, string>; units: ReadonlyMap<string, string> }) {
  if (frame.signals.length === 0 && frame.episodes.length === 0) return <p className={styles.muted}>Shu kungacha bu qatorlarda signal yoki epizod ma’lum emas.</p>
  return (
    <div className={styles.stack}>
      {frame.signals.length > 0 && (
        <>
          <p className={styles.subhead}>Shu kungacha ma’lum signallar ({formatNumber(frame.signals.length)})</p>
          <ul className={styles.list}>
            {frame.signals.map((s) => (
              <li key={s.signal_key}>
                {s.title} · {labels.get(s.series_key) ?? s.series_key} · ustuvorlik: {TIER_UZ[s.priority_tier]}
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
                {labels.get(e.series_key) ?? e.series_key} · {formatDate(e.start_date)} dan · {e.before_price} → {e.last_price} {units.get(e.series_key) ?? ''} ·{' '}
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
