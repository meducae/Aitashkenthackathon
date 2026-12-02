import { useEffect, useRef, useState } from 'react'
import type { IntroEngine } from './engine/IntroEngine'
import { DURATION, PHASE, STAGES } from './timeline'

/** Dev-only scrubber (?intro=debug[&t=1.6]) for frame-exact inspection of the timeline. */
export default function IntroDebugPanel({ engine }: { engine: IntroEngine }) {
  const [t, setT] = useState(engine.time)
  const [playing, setPlaying] = useState(false)
  const raf = useRef(0)

  useEffect(() => {
    if (!playing) return
    const loop = () => {
      setT(engine.time)
      if (engine.playing) raf.current = requestAnimationFrame(loop)
      else setPlaying(false)
    }
    raf.current = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf.current)
  }, [playing, engine])

  const marks = [
    ...STAGES.map((s) => ({ t: s.start, label: s.code })),
    { t: PHASE.travelStart, label: 'travel' },
    { t: DURATION, label: 'end' },
  ]

  return (
    <div className="intro-debug">
      <button
        type="button"
        onClick={() => {
          if (playing) {
            engine.pause()
            setPlaying(false)
          } else {
            engine.play(t >= DURATION ? 0 : t)
            setPlaying(true)
          }
        }}
      >
        {playing ? 'pause' : 'play'}
      </button>
      <input
        type="range"
        min={0}
        max={DURATION}
        step={1 / 60}
        value={t}
        onChange={(e) => {
          const v = Number(e.target.value)
          engine.seek(v)
          setT(v)
          setPlaying(false)
        }}
      />
      <output>{t.toFixed(3)}s</output>
      <div className="intro-debug__marks">
        {marks.map((m) => (
          <button
            key={m.label}
            type="button"
            onClick={() => {
              engine.seek(m.t)
              setT(m.t)
              setPlaying(false)
            }}
          >
            {m.label}
          </button>
        ))}
      </div>
    </div>
  )
}
