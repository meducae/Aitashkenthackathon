/**
 * A window splitter (WAI-ARIA separator with a value): drag it, or focus it and use the arrow keys (Shift for larger
 * steps), Home and End; a double click restores the default. `direction` says which way a positive move grows the
 * panel it sizes.
 */
import { useEffect, useEffectEvent, useRef, type KeyboardEvent, type PointerEvent } from 'react'
import styles from './TerminalLayout.module.css'

export interface SplitterProps {
  label: string
  controls: string
  orientation: 'vertical' | 'horizontal'
  /** +1: moving right (or down) grows the panel; -1: moving left (or up) grows it. */
  direction: 1 | -1
  value: number
  min: number
  max: number
  initial: number
  onChange: (value: number) => void
  onDragging?: (dragging: boolean) => void
}

const STEP = 16
const BIG_STEP = 64

export function Splitter({ label, controls, orientation, direction, value, min, max, initial, onChange, onDragging }: SplitterProps) {
  const drag = useRef<{ start: number; value: number } | null>(null)
  // A drag ends however the pointer is lost (the splitter hidden by a resize, the tab left) and on unmount.
  const end = () => {
    if (!drag.current) return
    drag.current = null
    onDragging?.(false)
  }
  const endOnUnmount = useEffectEvent(end)
  useEffect(() => () => endOnUnmount(), [])
  const axis = (e: PointerEvent) => (orientation === 'vertical' ? e.clientX : e.clientY)

  const onKeyDown = (e: KeyboardEvent) => {
    const step = e.shiftKey ? BIG_STEP : STEP
    const grow = orientation === 'vertical' ? (direction === 1 ? 'ArrowRight' : 'ArrowLeft') : direction === 1 ? 'ArrowDown' : 'ArrowUp'
    const shrink = orientation === 'vertical' ? (direction === 1 ? 'ArrowLeft' : 'ArrowRight') : direction === 1 ? 'ArrowUp' : 'ArrowDown'
    let next: number | null = null
    if (e.key === grow) next = value + step
    else if (e.key === shrink) next = value - step
    else if (e.key === 'Home') next = min
    else if (e.key === 'End') next = max
    if (next == null) return
    e.preventDefault()
    onChange(Math.min(max, Math.max(min, next)))
  }

  return (
    <div
      role="separator"
      tabIndex={0}
      aria-label={label}
      aria-controls={controls}
      aria-orientation={orientation}
      aria-valuenow={Math.round(value)}
      aria-valuemin={min}
      aria-valuemax={max}
      className={styles.splitter}
      data-orientation={orientation}
      onKeyDown={onKeyDown}
      onDoubleClick={() => onChange(initial)}
      onPointerDown={(e) => {
        if (e.button !== 0) return
        e.currentTarget.setPointerCapture?.(e.pointerId)
        drag.current = { start: axis(e), value }
        onDragging?.(true)
      }}
      onPointerMove={(e) => {
        if (!drag.current) return
        const next = drag.current.value + (axis(e) - drag.current.start) * direction
        onChange(Math.min(max, Math.max(min, next)))
      }}
      onPointerUp={(e) => {
        if (e.currentTarget.hasPointerCapture?.(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId)
        end()
      }}
      onPointerCancel={end}
      onLostPointerCapture={end}
    />
  )
}
