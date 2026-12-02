import type { ReactNode } from 'react';

import { cx } from '../../cx';
import styles from './PageHeader.module.css';

export interface PageHeaderProps {
  title: ReactNode;
  /** Context above the title, shown as a soft pill: "Sement · Toshkent". */
  eyebrow?: ReactNode;
  description?: ReactNode;
  /** Record facts: a Badge, a reference, data freshness. */
  meta?: ReactNode;
  /** At most one primary action plus secondary ones. Never a sticky binding button. */
  actions?: ReactNode;
  /** Breadcrumbs for detail pages. */
  breadcrumbs?: ReactNode;
  /** A decorative image (its URL), shown beside the title from 768 px up. */
  illustration?: string;
  /** id of the h1, for aria-labelledby on the page's main region. */
  titleId?: string;
  className?: string;
}

/**
 * The page's single h1 with its context. The h1 takes programmatic focus (tabIndex -1) so route changes can
 * move focus to it (WCAG 2.4.3). A measure line closes the header.
 */
export function PageHeader({
  title,
  eyebrow,
  description,
  meta,
  actions,
  breadcrumbs,
  illustration,
  titleId,
  className,
}: PageHeaderProps) {
  return (
    <header className={cx(styles.header, className)} data-illustrated={illustration ? '' : undefined}>
      {breadcrumbs}
      <div className={styles.top}>
        <div className={styles.text}>
          {eyebrow ? <p className={styles.eyebrow}>{eyebrow}</p> : null}
          <h1 id={titleId} tabIndex={-1} className={styles.title}>
            {title}
          </h1>
          {description ? <p className={styles.description}>{description}</p> : null}
        </div>
        {actions ? <div className={styles.actions}>{actions}</div> : null}
      </div>
      {meta ? <div className={styles.meta}>{meta}</div> : null}
      {illustration ? <PageArt src={illustration} /> : null}
    </header>
  );
}

/**
 * A decorative image beside a page title: hidden from assistive technology, and hidden below 768 px where the title
 * needs the width. A white ground multiplies into whatever surface it sits on.
 */
export function PageArt({ src, className }: { src: string; className?: string }) {
  return (
    <img className={cx(styles.art, className)} src={src} alt="" aria-hidden="true" width={480} height={480} decoding="async" />
  );
}
