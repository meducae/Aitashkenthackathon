import { cx } from '../../cx';
import { VisuallyHidden } from '../VisuallyHidden';
import styles from './Spinner.module.css';

export interface SpinnerProps {
  size?: 16 | 20 | 24 | 32;
  /**
   * Standalone use: a status message read to screen readers ("Yuklanmoqda…"). Omit inside a control that
   * already exposes its busy state (Button, a region with aria-busy): the spinner is then decorative.
   */
  label?: string;
  className?: string;
}

/** Indeterminate progress ring. Under reduced motion it stops turning and stays visible. */
export function Spinner({ size = 20, label, className }: SpinnerProps) {
  const ring = (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      width={size}
      height={size}
      className={cx(styles.spinner, className)}
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2.5" className={styles.track} />
      <path d="M12 3a9 9 0 0 1 9 9" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  );
  if (!label) return ring;
  return (
    <span role="status" className={styles.standalone}>
      {ring}
      <VisuallyHidden>{label}</VisuallyHidden>
    </span>
  );
}
