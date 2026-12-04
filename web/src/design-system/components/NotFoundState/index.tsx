import type { ReactNode } from 'react';

import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { Link } from '../Link';
import { StatePanel } from '../StatePanel';

export interface NotFoundStateProps {
  /** The parent list ("/ish"). */
  backHref: string;
  /** Names the destination: "Roʻyxatga qaytish". */
  backLabel: ReactNode;
  title?: ReactNode;
  description?: ReactNode;
  /** 1 when the 404 is the whole page (a record route), so the page keeps one h1. */
  headingLevel?: 1 | 2 | 3;
  className?: string;
}

/** A 404 for a record. Another participant's record looks exactly the same as a missing one. */
export function NotFoundState({ backHref, backLabel, title, description, headingLevel = 2, className }: NotFoundStateProps) {
  const t = useTranslations('ds.notFound');
  return (
    <StatePanel
      visual={<Icon name="search" size={40} />}
      title={title ?? t('title')}
      headingLevel={headingLevel}
      className={className}
      actions={
        <Link href={backHref} variant="standalone">
          {backLabel}
        </Link>
      }
    >
      <p>{description ?? t('description')}</p>
    </StatePanel>
  );
}
