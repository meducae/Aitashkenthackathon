/** The lab's page; lab.tsx mounts it. */
import { useEffect, useState } from 'react'
import { Mascot } from '../Mascot'
import type { EngineStats } from '../engine'
import type { MascotSize } from '../sizes'
import { MASCOT_STATES, type MascotState } from '../stateMachine'
import styles from './lab.module.css'

const params = new URLSearchParams(window.location.search)
const one = params.get('one') as MascotSize | null
const initial = (params.get('state') as MascotState | null) ?? 'idle'

function Stats() {
  const [text, setText] = useState('')
  useEffect(() => {
    let previous = 0
    const timer = window.setInterval(() => {
      const engines = [...((window as unknown as { __mascotStats?: Set<EngineStats> }).__mascotStats ?? [])]
      const frames = engines.reduce((sum, e) => sum + e.frames, 0)
      setText(
        `${engines.length} engine(s) · ${frames - previous} frames/s · ` +
          engines.map((e) => `dpr ${e.dpr} · ${e.calls} calls · ${e.triangles} tris · ${e.renderMs.toFixed(2)} ms · ${e.running ? 'running' : 'paused'}`).join(' | '),
      )
      previous = frames
    }, 1000)
    return () => window.clearInterval(timer)
  }, [])
  return <output className={styles.stats}>{text}</output>
}

export function Lab() {
  const [state, setState] = useState<MascotState>(initial)
  const [reduced, setReduced] = useState(false)
  useEffect(() => {
    if (reduced) document.documentElement.dataset.reducedMotion = 'true'
    else delete document.documentElement.dataset.reducedMotion
  }, [reduced])

  const switcher = (
    <div className={styles.controls}>
      {MASCOT_STATES.map((s) => (
        <button key={s} type="button" aria-pressed={state === s} onClick={() => setState(s)}>
          {s}
        </button>
      ))}
      <label>
        <input type="checkbox" checked={reduced} onChange={(e) => setReduced(e.target.checked)} /> reduced motion
      </label>
    </div>
  )

  if (one) {
    return (
      <main className={styles.page}>
        {switcher}
        <Mascot state={state} size={one} label="Mezon, AI tahlilchi" />
        <Stats />
      </main>
    )
  }
  return (
    <main className={styles.page}>
      {switcher}
      <div className={styles.row}>
        <Mascot state={state} size="lg" label="Mezon, AI tahlilchi" />
        <div className={styles.dark}>
          <Mascot state={state} size="md" />
        </div>
      </div>
      {(['md', 'sm'] as const).map((size) => (
        <div className={styles.row} key={size}>
          {MASCOT_STATES.map((s) => (
            <figure key={s} className={styles.cell}>
              <Mascot state={s} size={size} />
              <figcaption>{s}</figcaption>
            </figure>
          ))}
        </div>
      ))}
      <Stats />
    </main>
  )
}

