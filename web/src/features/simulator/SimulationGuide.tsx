/**
 * The scenario editor's first-use hint: one line on how a scenario is computed. Dismissed once, it stays hidden on this
 * device. Mezon is not shown here: it sits only beside «Dalilni ochish» (decision 74).
 */
import { useState } from 'react'
import { Button } from '../../design-system/components'
import styles from './Simulator.module.css'

export const GUIDE_KEY = 'xray.simulyator.guide'

function dismissed(): boolean {
  try {
    return window.localStorage.getItem(GUIDE_KEY) === 'seen'
  } catch {
    return false
  }
}

export function SimulationGuide() {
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
