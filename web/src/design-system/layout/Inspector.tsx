import { useId, type ReactNode } from 'react';

import { cx } from '../cx';
import styles from './workspace.module.css';

export interface WithInspectorProps {
  /** The analysis the inspector explains. */
  children: ReactNode;
  /** The inspector panel; absent, the analysis takes the full width. */
  inspector?: ReactNode;
  /** Inspector width from 1280 px; the default 22rem fits evidence rows and a source card. */
  width?: 'narrow' | 'default' | 'wide';
  className?: string;
}

/**
 * The analysis with an evidence inspector beside it from 1280 px; under that the inspector follows the analysis in
 * reading order. For detail opened on demand on smaller screens, use the Drawer.
 */
export function WithInspector({ children, inspector, width = 'default', className }: WithInspectorProps) {
  return (
    <div className={cx(styles.withInspector, className)} data-inspector={inspector ? width : undefined}>
      <div className={styles.withInspectorMain}>{children}</div>
      {inspector}
    </div>
  );
}

export interface InspectorProps {
  title: ReactNode;
  /** One line under the title: what is being inspected (a signal key, a seller code, a period). */
  subject?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  /** Stays in view while the analysis scrolls (from 1280 px). */
  sticky?: boolean;
  className?: string;
}

/** The evidence inspector: a complementary landmark with a navy top rule, compact type and its own scroll. */
export function Inspector({ title, subject, actions, children, sticky = true, className }: InspectorProps) {
  const headingId = `${useId()}-inspector`;
  return (
    <aside className={cx(styles.inspector, className)} aria-labelledby={headingId} data-sticky={sticky ? '' : undefined}>
      <div className={styles.inspectorHead}>
        <div className={styles.inspectorTitles}>
          <h2 id={headingId} className={styles.panelTitle}>
            {title}
          </h2>
          {subject != null && <p className={styles.panelMeta}>{subject}</p>}
        </div>
        {actions != null && <div className={styles.panelActions}>{actions}</div>}
      </div>
      {/* The body scrolls on its own from 1280 px, so it takes focus for keyboard scrolling (WCAG 2.1.1). */}
      <div className={styles.inspectorBody} tabIndex={0} role="group" aria-labelledby={headingId}>
        {children}
      </div>
    </aside>
  );
}
