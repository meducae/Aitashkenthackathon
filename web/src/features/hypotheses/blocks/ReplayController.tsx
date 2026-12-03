/**
 * The replay controller (directive 11 §14): play, pause and speed, the previous and next recorded date, a scrubber over
 * the recorded dates, the exact active date and the replay's event annotations. It stands only on dates with a stored
 * observation (weekly data steps week by week), never between them, and keeps no frame of its own: the host owns it
 * (the terminal state's `frame`), so a dock's map and charts follow the same value. Steps and playback report through
 * `onStep` (the host replaces the history entry); choosing an annotation is a selection (a new entry). Under reduced
 * motion there is no playback, only steps.
 */
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { Button, IconButton, SegmentedControl } from '../../../design-system/components'
import { useReducedMotion } from '../../../design-system/motion'
import { formatDate, formatNumber } from '../../../lib/format'
import styles from '../HypothesesPage.module.css'
import { REPLAY_SPEEDS, REPLAY_STEP_MS, snapToRecorded, type ReplayAnnotation, type ReplaySpeed } from './replay'

export interface ReplayControllerProps {
  /** The recorded dates, in order (`recordedDates`). */
  dates: readonly string[]
  /** The active date: one of `dates`. */
  current: string
  /** A step, the scrubber or playback moved to this recorded date. */
  onStep: (date: string) => void
  annotations?: readonly ReplayAnnotation[]
  /** The terminal state's `event`: its annotation is marked as current. */
  selectedEvent?: string | null
  /** An annotation was chosen; `date` is the recorded date it lands on. Without it the controller just steps there. */
  onSelectAnnotation?: (annotation: ReplayAnnotation, date: string) => void
  /** What the host says about the active date, after it in the readout. */
  detail?: ReactNode
}

type SpeedId = `${ReplaySpeed}`
const SPEED_OPTIONS = REPLAY_SPEEDS.map((s) => ({ id: String(s) as SpeedId, label: `${formatNumber(s, Number.isInteger(s) ? 0 : 1)}×` }))
/** Up to this many annotations the list starts open. */
const ANNOTATIONS_OPEN = 6

export function ReplayController({ dates, current, onStep, annotations = [], selectedEvent = null, onSelectAnnotation, detail }: ReplayControllerProps) {
  const reduced = useReducedMotion()
  const sliderId = useId()
  const [playing, setPlaying] = useState(false)
  // Set while a replay restarted from its end waits for the host to move back to the first date.
  const [restarting, setRestarting] = useState(false)
  const [speed, setSpeed] = useState<ReplaySpeed>(1)
  const last = dates.length - 1
  const at = Math.max(0, dates.indexOf(current))
  const atEnd = at >= last
  if (restarting && !atEnd) setRestarting(false)
  // Playback ends for good on the last date or under reduced motion: stepping back afterwards never resumes it.
  if (playing && !restarting && (atEnd || reduced)) setPlaying(false)
  const running = playing && !reduced && !atEnd
  const next = dates[at + 1]

  // The host's callback changes with its renders; the timer reads the latest without restarting.
  const stepRef = useRef(onStep)
  useEffect(() => {
    stepRef.current = onStep
  })
  useEffect(() => {
    if (!running || next === undefined) return undefined
    const timer = window.setTimeout(() => stepRef.current(next), REPLAY_STEP_MS / speed)
    return () => window.clearTimeout(timer)
  }, [running, next, speed])

  // A manual step stops playback.
  const go = (i: number) => {
    setPlaying(false)
    setRestarting(false)
    const date = dates[Math.max(0, Math.min(i, last))]
    if (date !== undefined && date !== current) onStep(date)
  }
  const choose = (a: ReplayAnnotation, date: string) => {
    setPlaying(false)
    setRestarting(false)
    if (onSelectAnnotation) onSelectAnnotation(a, date)
    else if (date !== current) onStep(date)
  }

  return (
    <div className={styles.stack}>
      <div className={styles.replayControls}>
        <Button size="sm" variant="tertiary" onPress={() => go(0)} isDisabled={at === 0}>
          Boshiga
        </Button>
        <IconButton size="sm" variant="secondary" icon="chevron-left" label="Oldingi kuzatuv" onPress={() => go(at - 1)} isDisabled={at === 0} />
        {!reduced && (
          <Button
            size="sm"
            variant="secondary"
            iconStart={running ? 'pause' : 'play'}
            isDisabled={last < 1}
            onPress={() => {
              if (running) {
                setPlaying(false)
                return
              }
              if (atEnd) {
                setRestarting(true)
                onStep(dates[0])
              }
              setPlaying(true)
            }}
          >
            {running ? 'To‘xtatish' : 'Ijro etish'}
          </Button>
        )}
        <IconButton size="sm" variant="secondary" icon="chevron-right" label="Keyingi kuzatuv" onPress={() => go(at + 1)} isDisabled={atEnd} />
        {!reduced && (
          <SegmentedControl<SpeedId> label="Ijro tezligi" size="sm" options={SPEED_OPTIONS} value={String(speed) as SpeedId} onChange={(v) => setSpeed(Number(v) as ReplaySpeed)} />
        )}
        <span className={styles.replayScrub}>
          <label className={styles.replaySliderLabel} htmlFor={sliderId}>
            Sana
          </label>
          <input
            id={sliderId}
            className={styles.replaySlider}
            type="range"
            min={0}
            max={Math.max(last, 0)}
            step={1}
            value={at}
            aria-valuetext={formatDate(current)}
            onChange={(e) => go(Number(e.target.value))}
          />
        </span>
      </div>
      {reduced && <p className={styles.note}>Harakatni kamaytirish yoqilgan: avtomatik ijro o‘chirilgan, sanalarni qadam-baqadam ko‘ring.</p>}
      <p className={styles.text} aria-live={running ? 'off' : 'polite'}>
        <strong>
          <time dateTime={current}>{formatDate(current)}</time>
        </strong>{' '}
        · {formatNumber(at + 1)} / {formatNumber(dates.length)} kuzatuv sanasi
        {detail ? <> · {detail}</> : null}
      </p>
      {annotations.length > 0 && <AnnotationList annotations={annotations} dates={dates} selectedEvent={selectedEvent} onChoose={choose} />}
    </div>
  )
}

/** The replay's events by date; each moves the replay to the recorded date it lands on. */
function AnnotationList({
  annotations,
  dates,
  selectedEvent,
  onChoose,
}: {
  annotations: readonly ReplayAnnotation[]
  dates: readonly string[]
  selectedEvent: string | null
  onChoose: (a: ReplayAnnotation, date: string) => void
}) {
  const [open, setOpen] = useState(annotations.length <= ANNOTATIONS_OPEN)
  return (
    <details open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className={styles.muted}>Hodisalar ({formatNumber(annotations.length)})</summary>
      {open && (
        <ul className={styles.annotationList} aria-label="Takrorlash hodisalari">
          {annotations.map((a) => {
            const target = snapToRecorded(dates, a.date)
            return (
              <li key={a.key}>
                <button
                  type="button"
                  className={styles.chip}
                  data-kind={a.kind}
                  aria-current={a.key === selectedEvent ? 'true' : undefined}
                  disabled={target === null}
                  onClick={() => target !== null && onChoose(a, target)}
                >
                  <span className={styles.annotationMark} aria-hidden="true" />
                  {formatDate(a.date)} · {a.label}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </details>
  )
}
