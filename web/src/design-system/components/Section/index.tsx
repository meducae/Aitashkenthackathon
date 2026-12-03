import { useId, type ReactNode } from 'react';

import { cx } from '../../cx';
import styles from './Section.module.css';

export interface SectionProps {
  title: ReactNode;
  /** h2 by default; pick the level that fits the page outline. */
  level?: 2 | 3 | 4;
  description?: ReactNode;
  /** Section-level actions (Barchasi, Eksport). */
  actions?: ReactNode;
  children: ReactNode;
  id?: string;
  className?: string;
}

/** A titled region of a page: a heavy rule, the heading, the content. Labelled by its heading for landmark navigation. */
export function Section({ title, level = 2, description, actions, children, id, className }: SectionProps) {
  const generatedId = useId();
  const headingId = `${id ?? generatedId}-heading`;
  const Heading = `h${level}` as const;
  return (
    <section id={id} aria-labelledby={headingId} className={cx(styles.section, className)} data-level={level}>
      <div className={styles.head}>
        <Heading id={headingId} className={styles.title}>
          {title}
        </Heading>
        {actions ? <div className={styles.actions}>{actions}</div> : null}
      </div>
      {description ? <p className={styles.description}>{description}</p> : null}
      <div className={styles.body}>{children}</div>
    </section>
  );
}
