import type { ReactNode } from 'react';

import { cx } from '../../cx';
import { Icon } from '../../icons/Icon';
import { ProductIcon } from '../../icons/ProductIcon';
import type { IconName } from '../../icons/registry';
import { STATUS_ICON, type StatusTone } from '../../icons/statusIcons';
import styles from './Badge.module.css';

export type BadgeTone = 'neutral' | 'primary' | 'bor' | 'kerak' | StatusTone;

export interface BadgeProps {
  children: ReactNode;
  tone?: BadgeTone;
  /**
   * Overrides the glyph. Status tones always carry a shape (their default icon), and BOR and KERAK their
   * product glyph, so colour never carries meaning alone.
   */
  icon?: IconName;
  /** A custom decorative glyph (e.g. a stage shape); wins over `icon`. */
  glyph?: ReactNode;
  size?: 'md' | 'sm';
  className?: string;
}

function isStatusTone(tone: BadgeTone): tone is StatusTone {
  return tone === 'info' || tone === 'success' || tone === 'warning' || tone === 'critical';
}

/** Status tag (the only pill shape in the system): glyph + text + tone colour. Not interactive. */
export function Badge({ children, tone = 'neutral', icon, glyph, size = 'md', className }: BadgeProps) {
  const iconSize = size === 'sm' ? 12 : 16;
  let mark: ReactNode = glyph ?? null;
  if (mark === null && icon) mark = <Icon name={icon} size={iconSize} />;
  else if (mark === null && isStatusTone(tone)) mark = <Icon name={STATUS_ICON[tone]} size={iconSize} />;
  else if (mark === null && (tone === 'bor' || tone === 'kerak'))
    mark = <ProductIcon name={tone} size={16} className={styles.productGlyph} />;

  return (
    <span className={cx(styles.badge, className)} data-tone={tone} data-size={size}>
      {mark}
      <span className={styles.label}>{children}</span>
    </span>
  );
}
