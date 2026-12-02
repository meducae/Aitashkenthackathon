import { useId, type ReactNode } from 'react';

import { DemoBadge } from '../components/DemoBadge';
import { cx } from '../cx';
import styles from './workspace.module.css';

/**
 * Panel levels (directive 08), told apart by fill and rule, never by shadow:
 * - primary: the screen's dominant analysis (chart, map, matrix);
 * - secondary: supporting panels beside or under it;
 * - utility: filters, toolbars and context strips, on the sunken fill without a frame;
 * - inspector: evidence and detail beside the analysis, marked by a navy top rule.
 */
export type PanelLevel = 'primary' | 'secondary' | 'utility' | 'inspector';

export interface PanelProps {
  level?: PanelLevel;
  /** Heading; with one the panel is a region named by it. */
  title?: ReactNode;
  /** h2 by default; pick the level that fits the page outline. */
  headingLevel?: 2 | 3 | 4;
  /** One line beside the title: as-of date, source, row count. */
  meta?: ReactNode;
  actions?: ReactNode;
  footer?: ReactNode;
  /** Body without padding, for a table or chart that runs edge to edge. */
  flush?: boolean;
  /**
   * Simulation or estimate output: the violet simulation surface and a visible "Simulyatsiya" tag, so it never reads
   * as observed data (README decision 27).
   */
  simulated?: boolean;
  /**
   * Content computed from labelled synthetic demo data (README decision 53): the small neutral "Namuna maʼlumot" badge
   * in the head. A panel shows either real data or demo data, never both.
   */
  demo?: boolean;
  /** Accessible name when the panel has no visible title. */
  'aria-label'?: string;
  id?: string;
  className?: string;
  children: ReactNode;
}

/** The dense panel: a compact head (title, meta, actions), a hairline, the content, on the panel radius (decision 56). */
export function Panel({
  level = 'primary',
  title,
  headingLevel = 2,
  meta,
  actions,
  footer,
  flush = false,
  simulated = false,
  demo = false,
  'aria-label': ariaLabel,
  id,
  className,
  children,
}: PanelProps) {
  const generatedId = useId();
  const headingId = `${id ?? generatedId}-title`;
  const Heading = `h${headingLevel}` as const;
  const hasHead = title != null || meta != null || actions != null || simulated || demo;
  const named = title != null || ariaLabel != null;
  const Element = named ? 'section' : 'div';
  return (
    <Element
      id={id}
      className={cx(styles.panel, className)}
      data-level={level}
      data-flush={flush ? '' : undefined}
      data-simulated={simulated ? '' : undefined}
      data-demo={demo ? '' : undefined}
      aria-labelledby={title != null ? headingId : undefined}
      aria-label={title == null ? ariaLabel : undefined}
    >
      {hasHead && (
        <div className={styles.panelHead}>
          {title != null && (
            <Heading id={headingId} className={styles.panelTitle}>
              {title}
            </Heading>
          )}
          {simulated && <span className={styles.simTag}>Simulyatsiya</span>}
          {demo && <DemoBadge />}
          {meta != null && <span className={styles.panelMeta}>{meta}</span>}
          {actions != null && <div className={styles.panelActions}>{actions}</div>}
        </div>
      )}
      <div className={styles.panelBody}>{children}</div>
      {footer != null && <div className={styles.panelFooter}>{footer}</div>}
    </Element>
  );
}
