import type { ReactElement, ReactNode } from 'react';
import { OverlayArrow, Tooltip as AriaTooltip, TooltipTrigger } from 'react-aria-components';

import styles from './Tooltip.module.css';

export interface TooltipProps {
  /** Supplementary text only. Essential information (risks, limits, totals) never lives only in a tooltip. */
  content: ReactNode;
  /** One focusable React Aria trigger (Button, IconButton's inner button, Link). */
  children: ReactElement;
  placement?: 'top' | 'bottom' | 'start' | 'end';
  delay?: number;
}

/** Hover and focus hint: dismissible with Esc, hoverable, stays while pointed at (WCAG 1.4.13). */
export function Tooltip({ content, children, placement = 'top', delay = 600 }: TooltipProps) {
  return (
    <TooltipTrigger delay={delay} closeDelay={150}>
      {children}
      <AriaTooltip placement={placement} offset={8} className={styles.tooltip}>
        <OverlayArrow className={styles.arrow}>
          <svg width={10} height={6} viewBox="0 0 10 6" aria-hidden="true">
            <path d="M0 0 5 6 10 0z" />
          </svg>
        </OverlayArrow>
        {content}
      </AriaTooltip>
    </TooltipTrigger>
  );
}
