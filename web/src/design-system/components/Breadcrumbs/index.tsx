import type { ReactNode } from 'react';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { Link } from '../Link';
import styles from './Breadcrumbs.module.css';

export interface BreadcrumbItem {
  label: ReactNode;
  /** Every item but the last links to a built route; the last is the current page. */
  href?: string;
}

export interface BreadcrumbsProps {
  items: readonly BreadcrumbItem[];
  className?: string;
}

/** Where a record sits (pro and operator detail pages). The current page is marked with aria-current. */
export function Breadcrumbs({ items, className }: BreadcrumbsProps) {
  const t = useTranslations('ds.breadcrumbs');
  return (
    <nav aria-label={t('label')} className={cx(styles.breadcrumbs, className)}>
      <ol className={styles.list}>
        {items.map((item, index) => {
          const isCurrent = index === items.length - 1;
          return (
            <li key={index} className={styles.item}>
              {isCurrent || !item.href ? (
                <span aria-current={isCurrent ? 'page' : undefined} className={styles.current}>
                  {item.label}
                </span>
              ) : (
                <Link href={item.href}>{item.label}</Link>
              )}
              {isCurrent ? null : <Icon name="chevron-right" size={12} className={styles.separator} />}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
