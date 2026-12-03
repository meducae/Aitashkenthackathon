// The lab's two views (lab.tsx mounts one of them); development only.
import { useCallback, useEffect, useState } from 'react'
import { MEZON_GLB_URL } from '../assets'
import { Mezon } from '../Mezon'
import MezonCanvas from '../MezonCanvas'
import { MEZON_STATES, type MezonPose, type MezonState } from '../motion'

export function Still({ state, px, yaw, fixedPose }: { state: MezonState; px: number; yaw?: number; fixedPose?: MezonPose }) {
  const onReady = useCallback(() => {
    document.body.dataset.ready = '1'
  }, [])
  const onFatal = useCallback(() => {
    document.body.dataset.failed = '1'
  }, [])
  return (
    <div data-testid="still" style={{ position: 'relative', width: px, height: px }}>
      <MezonCanvas url={MEZON_GLB_URL} state={state} still yaw={yaw} fixedPose={fixedPose} onReady={onReady} onContextLost={onFatal} onFatal={onFatal} />
    </div>
  )
}

export function Lab() {
  const [state, setState] = useState<MezonState>('kutish')
  const [key, setKey] = useState(1)
  const [opened, setOpened] = useState(0)
  const [frames, setFrames] = useState(0)
  useEffect(() => {
    const timer = window.setInterval(() => {
      const stats = (window as unknown as { __mezonStats?: Set<{ frames: number }> }).__mezonStats
      setFrames([...(stats ?? [])].reduce((sum, s) => sum + s.frames, 0))
    }, 250)
    return () => window.clearInterval(timer)
  }, [])
  return (
    <main style={{ padding: 'var(--tz-space-6)', display: 'grid', alignContent: 'start', gap: 'var(--tz-space-6)', background: 'var(--tz-color-canvas)', minHeight: '100svh' }}>
      <h1 style={{ margin: 0, font: 'var(--tz-type-h2)' }}>Mezon lab</h1>
      <div style={{ display: 'flex', gap: 'var(--tz-space-2)', flexWrap: 'wrap' }}>
        {MEZON_STATES.map((s) => (
          <button key={s} type="button" aria-pressed={s === state} onClick={() => setState(s)} data-state-button={s}>
            {s}
          </button>
        ))}
        <button type="button" onClick={() => setKey((k) => k + 1)} data-new-selection>
          yangi tanlov ({key})
        </button>
        <output data-frames={frames}>kadrlar: {frames}</output>
        <output data-opened={opened}>dalil ochildi: {opened}</output>
      </div>
      <div style={{ display: 'flex', gap: 'var(--tz-space-8)', alignItems: 'center', flexWrap: 'wrap' }}>
        {(['compact', 'md', 'lg'] as const).map((size) => (
          <div key={size} style={{ padding: 'var(--tz-space-4)', background: 'var(--tz-color-surface)', border: '1px solid var(--tz-color-border)', borderRadius: 'var(--tz-radius-panel)' }}>
            <Mezon state={state} size={size} selectionKey={key} onOpenEvidence={() => setOpened((n) => n + 1)} />
          </div>
        ))}
      </div>
    </main>
  )
}
