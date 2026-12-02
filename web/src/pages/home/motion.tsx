/**
 * Editorial motion for the landing (directive 02 §2), kept to a few deliberate moments: masked line reveals for
 * section headings and sliding digits for headline figures. Both run once, when the element first enters the
 * viewport, and are static under reduced motion (OS setting or the user's preference). CSS lives in landing.css.
 */
import type { CSSProperties, ElementType } from 'react'
import { useReducedMotionPreference } from '../../design-system/hooks/useReducedMotionPreference'
import { useInViewOnce } from './useInViewOnce'

/** A heading whose lines slide up from behind a mask, one after another. */
export function RevealLines({
  as: Tag = 'h2',
  lines,
  className,
  id,
}: {
  as?: ElementType
  lines: readonly string[]
  className?: string
  id?: string
}) {
  const [ref, seen] = useInViewOnce<HTMLElement>()
  const still = useReducedMotionPreference()
  return (
    <Tag ref={ref} id={id} className={className} data-reveal={still ? 'still' : seen ? 'in' : 'out'}>
      {lines.map((line, i) => (
        <span key={line} className="lp-mask">
          <span className="lp-mask__line" style={{ '--i': i } as CSSProperties}>
            {line}
          </span>
        </span>
      ))}
    </Tag>
  )
}

/**
 * A formatted figure whose characters rise into place from behind a mask, one after another (the "sliding number"
 * pattern, without rolling through other digits, so no wrong value is ever on screen). The characters are hidden from
 * assistive tech; screen readers get one reading, `label` (default: the text), from a visually hidden copy.
 */
export function SlidingNumber({ text, label, className }: { text: string; label?: string; className?: string }) {
  // Any visible part counts: a figure must never sit masked inside a card that is on screen.
  const [ref, seen] = useInViewOnce<HTMLSpanElement>('0px')
  const still = useReducedMotionPreference()
  return (
    <span ref={ref} className={`lp-sliding ${className ?? ''}`} data-reveal={still ? 'still' : seen ? 'in' : 'out'}>
      <span className="lp-sr">{label ?? text}</span>
      {[...text].map((ch, i) => (
        <span key={i} className="lp-sliding__mask" aria-hidden="true">
          <span className="lp-sliding__char" style={{ '--i': i } as CSSProperties}>
            {ch === ' ' ? '\u00a0' : ch}
          </span>
        </span>
      ))}
    </span>
  )
}
