import type { ReactNode } from 'react';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Link } from '../Link';
import { VisuallyHidden } from '../VisuallyHidden';
import styles from './DescriptionList.module.css';

export interface DescriptionItem {
  id: string;
  term: ReactNode;
  /** null or undefined reads "Koʻrsatilmagan" (a skipped optional field), never an empty cell. */
  description?: ReactNode;
  /** Secondary line, e.g. where the value came from ("matningizdan"). */
  note?: ReactNode;
  /** Link back to the step that edits this value. `context` names the field for screen readers. */
  change?: { href: string; context: string };
}

export interface DescriptionListProps {
  items: readonly DescriptionItem[];
  /** Term and value side by side from 768 px (default), or always stacked. */
  layout?: 'columns' | 'stacked';
  className?: string;
}

/**
 * Key/value review list (audit D8): rows separated by rules, an optional "Oʻzgartirish" link per row with hidden
 * context ("Oʻzgartirish: miqdor"), stacked on phones.
 */
export function DescriptionList({ items, layout = 'columns', className }: DescriptionListProps) {
  const t = useTranslations('ds.descriptionList');
  return (
    <dl className={cx(styles.list, className)} data-layout={layout}>
      {items.map((item) => {
        const empty = item.description === undefined || item.description === null || item.description === '';
        return (
          <div key={item.id} className={styles.row}>
            <dt className={styles.term}>{item.term}</dt>
            <dd className={styles.description}>
              {empty ? <span className={styles.notProvided}>{t('notProvided')}</span> : item.description}
              {item.note ? <span className={styles.note}>{item.note}</span> : null}
            </dd>
            {item.change ? (
              <dd className={styles.action}>
                <Link href={item.change.href}>
                  {t('change')}
                  <VisuallyHidden>{`: ${item.change.context}`}</VisuallyHidden>
                </Link>
              </dd>
            ) : null}
          </div>
        );
      })}
    </dl>
  );
}
