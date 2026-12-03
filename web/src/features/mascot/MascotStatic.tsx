import { memo, useMemo } from 'react'
import styles from './Mascot.module.css'
import { bounds, projectRobot, type Face } from './robot'
import type { MascotState } from './stateMachine'

const PAINT_CLASS: Record<Face['paint'], string> = {
  graphite: styles.body,
  navy: styles.shell,
  trim: styles.trim,
  lit: styles.lit,
  eye: styles.eye,
  pupil: styles.body,
  lid: styles.body,
}

/**
 * Mezon as a flat picture of the same voxel robot as the 3D model (robot.ts), from a fixed three-quarter view: what
 * shows before the 3D chunk arrives, without WebGL, under reduced motion, on narrow screens and after a lost WebGL
 * context. It shows the state without motion (the face: smile, "o", frown and lids; the accent's colour; the slate
 * while presenting), with an optional slow pulse of the mouth while thinking that stops under reduced motion. Colours
 * are the design tokens, through Mascot.module.css; each cube face is lit like the 3D one (top lighter, side darker).
 */
export const MascotStatic = memo(function MascotStatic({ state, hidden }: { state: MascotState; hidden: boolean }) {
  const { faces, viewBox } = useMemo(() => {
    const faces = projectRobot(state)
    const b = bounds(faces)
    const pad = 0.6
    return { faces, viewBox: `${(b.minX - pad).toFixed(2)} ${(b.minY - pad).toFixed(2)} ${(b.maxX - b.minX + 2 * pad).toFixed(2)} ${(b.maxY - b.minY + 2 * pad).toFixed(2)}` }
  }, [state])
  return (
    <svg
      className={styles.still}
      data-hidden={hidden || undefined}
      data-state={state}
      viewBox={viewBox}
      aria-hidden="true"
      focusable="false"
      data-testid="mascot-static"
    >
      {faces.map((f, i) => (
        <polygon
          key={i}
          points={f.points}
          className={f.part === 'mouth' ? `${PAINT_CLASS[f.paint]} ${styles.visor}` : PAINT_CLASS[f.paint]}
          data-f={f.facing}
          data-part={f.part}
        />
      ))}
    </svg>
  )
})
