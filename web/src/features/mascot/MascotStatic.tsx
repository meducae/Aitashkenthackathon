import { memo } from 'react'
import styles from './Mascot.module.css'
import type { MascotState } from './stateMachine'

/** How much of the visor line is lit per state, as in the 3D pose (visorWidth). */
const VISOR_WIDTH: Record<MascotState, number> = { idle: 18, thinking: 25, presenting: 22, warning: 15, error: 11 }

/**
 * Mezon as a flat picture of the 3D model's silhouette, seen from the front. It is what shows at the small size, before
 * the 3D chunk arrives, without WebGL, under reduced motion, on narrow screens and after a lost WebGL context. It shows
 * the state without motion (visor colour and width, the slate while presenting), with an optional slow pulse of the
 * visor while thinking that stops under reduced motion. Colours are the design tokens, through Mascot.module.css.
 */
export const MascotStatic = memo(function MascotStatic({ state, hidden }: { state: MascotState; hidden: boolean }) {
  const visor = VISOR_WIDTH[state]
  const presenting = state === 'presenting'
  return (
    <svg
      className={styles.still}
      data-hidden={hidden || undefined}
      data-state={state}
      viewBox="0 0 100 100"
      aria-hidden="true"
      focusable="false"
      data-testid="mascot-static"
    >
      {/* Orbit ring, back half, behind the body. */}
      <path className={styles.ringBack} d="M8 58 A42 8 0 0 1 92 58" />
      <ellipse className={styles.lit} cx="50" cy="87" rx="8" ry="1.8" />
      <path className={styles.trim} d="M43 79 L57 79 L55 85 L45 85 Z" />
      {/* Torso, chest plate and core. */}
      <path
        className={styles.body}
        d="M44 81 C42 72 36 62 31 54 C29 50 31 47 36 46 L64 46 C69 47 71 50 69 54 C64 62 58 72 56 81 Z"
      />
      <rect className={styles.shell} x="40" y="54" width="20" height="14" rx="3" />
      <circle className={styles.coreRing} cx="50" cy="61" r="3.3" />
      <circle className={styles.lit} cx="50" cy="61" r="1.7" />
      {/* Left arm. */}
      <circle className={styles.shell} cx="29" cy="51" r="6" />
      <rect className={styles.body} x="24" y="53" width="7" height="16" rx="3.5" />
      <rect className={styles.trim} x="24.3" y="68" width="6.4" height="14" rx="3.2" />
      <rect className={styles.shell} x="23.8" y="81" width="7.4" height="6" rx="2" />
      {/* Right arm: at rest, or lifting the evidence slate (blank by design). */}
      <circle className={styles.shell} cx="71" cy="51" r="6" />
      <rect className={styles.body} x="69" y="53" width="7" height="16" rx="3.5" />
      {presenting ? (
        <>
          <rect className={styles.trim} x="69.3" y="64" width="6.4" height="14" rx="3.2" transform="rotate(-58 72.5 68)" />
          <rect className={styles.lit} data-part="slate" x="73" y="47" width="24" height="16" rx="1.6" />
          <rect className={styles.glass} x="74.4" y="48.4" width="21.2" height="13.2" rx="1" />
        </>
      ) : (
        <>
          <rect className={styles.trim} x="69.3" y="68" width="6.4" height="14" rx="3.2" />
          <rect className={styles.shell} x="68.8" y="81" width="7.4" height="6" rx="2" />
        </>
      )}
      {/* Neck, head, side pods, visor glass and its lit line. */}
      <rect className={styles.trim} x="46.5" y="40" width="7" height="7" />
      <rect className={styles.shell} x="35" y="16" width="30" height="25" rx="7" />
      <rect className={styles.trim} x="32.6" y="25" width="3" height="7" rx="1.2" />
      <rect className={styles.trim} x="64.4" y="25" width="3" height="7" rx="1.2" />
      <rect className={styles.glass} x="36.5" y="23.5" width="27" height="8" rx="4" />
      <rect className={styles.visor} data-part="visor" x={50 - visor / 2} y="26.6" width={visor} height="1.9" rx="0.95" />
      {/* Orbit ring, front half, over the body, with its three data nodes. */}
      <path className={styles.ringFront} d="M8 58 A42 8 0 0 0 92 58" />
      <circle className={styles.lit} cx="21" cy="63.6" r="1.1" />
      <circle className={styles.lit} cx="62" cy="65.8" r="1.1" />
      <circle className={styles.lit} cx="88" cy="61" r="1.1" />
    </svg>
  )
})
