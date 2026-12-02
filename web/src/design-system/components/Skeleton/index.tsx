import { cx } from '../../cx';
import type { StyleWithVars } from '../../layout/space';
import styles from './Skeleton.module.css';

export interface SkeletonProps {
  /** text: lines of body text; block: a box in the final geometry; circle: an avatar or marker. */
  shape?: 'text' | 'block' | 'circle';
  width?: string;
  height?: string;
  /** Number of text lines; the last one is shorter. */
  lines?: number;
  className?: string;
}

/**
 * Placeholder in the final layout dimensions, so nothing shifts when data arrives. Hidden from assistive
 * technology: the loading region itself carries aria-busy and the delayed "Yuklanmoqda" announcement.
 */
export function Skeleton({ shape = 'text', width, height, lines = 1, className }: SkeletonProps) {
  const style: StyleWithVars = { '--skeleton-width': width, '--skeleton-height': height };
  if (shape === 'text') {
    return (
      <span className={cx(styles.lines, className)} style={style} aria-hidden="true">
        {Array.from({ length: lines }, (_, index) => (
          <span key={index} className={styles.line} data-last={index === lines - 1 && lines > 1} />
        ))}
      </span>
    );
  }
  return <span className={cx(styles.block, className)} data-shape={shape} style={style} aria-hidden="true" />;
}
