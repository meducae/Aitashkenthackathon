import { cx } from '../cx';
import { ICONS, type IconName, type IconPair } from './registry';
import styles from './Icon.module.css';

export type { IconName };
export type IconSize = 12 | 14 | 16 | 20 | 24 | 32 | 40;

export interface IconProps {
  name: IconName;
  size?: IconSize;
  /** Accessible name. Without one the icon is decorative and hidden from assistive technology. */
  label?: string;
  /** Selected or active state: the filled form of the same glyph. */
  filled?: boolean;
  className?: string;
}

/** The only way to render an interface icon: one family, even size, hidden from assistive tech unless labelled. */
export function Icon({ name, size = 20, label, filled = false, className }: IconProps) {
  const pair: IconPair = ICONS[name];
  const glyph = (filled && pair.fill) || pair.line;
  const a11y = label ? ({ role: 'img', 'aria-label': label } as const) : ({ 'aria-hidden': true } as const);
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      focusable="false"
      className={cx(styles.icon, className)}
      {...a11y}
    >
      {glyph}
    </svg>
  );
}
