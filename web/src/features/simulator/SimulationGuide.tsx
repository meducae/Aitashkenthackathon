/**
 * Mezon as the simulation guide (directive 08), beside the scenario editor's first-use hint. It is idle while the analyst
 * edits, thinks while the server checks or starts the scenario, and warns when the server rejects it. It is decorative:
 * the line beside it carries the meaning. Dismissed once, the hint stays hidden on this device. Never beside charts or
 * tables (docs/design/MASCOT.md).
 */
import { useState, useSyncExternalStore } from 'react'
import { Button } from '../../design-system/components'
import { Mascot, type MascotState } from '../mascot'
import type { EditorPhase } from './ScenarioEditor'
import styles from './Simulator.module.css'

export const GUIDE_KEY = 'xray.simulyator.guide'

// Under 640 px Mezon is the static picture at any size (MASCOT.md), so phones get the small one beside the text.
const WIDE = '(min-width: 640px)'
const media = () => (typeof window.matchMedia === 'function' ? window.matchMedia(WIDE) : null)

function useWide(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const m = media()
      m?.addEventListener('change', onChange)
      return () => m?.removeEventListener('change', onChange)
    },
    () => media()?.matches ?? false,
    () => false,
  )
}

/** Mezon in the simulation guide: decorative, md on wide screens and sm on phones. */
export function GuideMascot({ state }: { state: MascotState }) {
  return <Mascot state={state} size={useWide() ? 'md' : 'sm'} />
}

const GUIDE_STATE: Record<EditorPhase, MascotState> = {
  editing: 'idle',
  checking: 'thinking',
  starting: 'thinking',
  invalid: 'warning',
  ready: 'idle',
}

function dismissed(): boolean {
  try {
    return window.localStorage.getItem(GUIDE_KEY) === 'seen'
  } catch {
    return false
  }
}

export function SimulationGuide({ phase }: { phase: EditorPhase }) {
  const [open, setOpen] = useState(() => !dismissed())
  if (!open) return null
  const dismiss = () => {
    try {
      window.localStorage.setItem(GUIDE_KEY, 'seen')
    } catch {
      // storage unavailable: the hint returns next time
    }
    setOpen(false)
  }
  return (
    <section className={styles.guide} aria-labelledby="sim-guide-title">
      <GuideMascot state={GUIDE_STATE[phase]} />
      <div className={styles.guideText}>
        <h3 id="sim-guide-title" className={styles.guideTitle}>
          Ssenariy qanday ishlaydi
        </h3>
        <p className={styles.guideLine}>
          Ssenariy — bazaviy hisobga qo‘shilgan zarbalar: ikkalasi bir xil tasodifiy sonlar bilan hisoblanadi, natija —
          ularning farqi.
        </p>
        <Button variant="tertiary" size="sm" onPress={dismiss}>
          Tushunarli
        </Button>
      </div>
    </section>
  )
}
