import type { ReactNode } from 'react';
import { Link as RouterLink } from 'react-router';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { VisuallyHidden } from '../VisuallyHidden';
import styles from './Link.module.css';

export interface LinkProps {
  /** Internal paths are router paths ("/metodologiya"); http(s) URLs open in a new tab and are marked as external. */
  href: string;
  children: ReactNode;
  /** inline: within text. standalone: a navigational link on its own line, with a chevron. */
  variant?: 'inline' | 'standalone';
  className?: string;
  'aria-label'?: string;
  'aria-current'?: 'page' | 'step' | 'location' | 'true';
}

const EXTERNAL = /^https?:\/\//i;
const OTHER_SCHEME = /^[a-z][a-z\d+.-]*:/i;

/** Every link in the app: client-side navigation through the router, or a marked external link. */
export function Link({ href, children, variant = 'inline', className, ...aria }: LinkProps) {
  const t = useTranslations('ds');
  const classes = cx(styles.link, className);

  if (EXTERNAL.test(href)) {
    return (
      <a href={href} target="_blank" rel="noreferrer" className={classes} data-variant={variant} {...aria}>
        {children}
        <Icon name="external" size={16} className={styles.icon} />
        <VisuallyHidden>{` (${t('externalLink')})`}</VisuallyHidden>
      </a>
    );
  }

  // mailto:, tel: and other schemes leave the app without a new tab.
  if (OTHER_SCHEME.test(href)) {
    return (
      <a href={href} className={classes} data-variant={variant} {...aria}>
        {children}
      </a>
    );
  }

  return (
    <RouterLink to={href} className={classes} data-variant={variant} {...aria}>
      {children}
      {variant === 'standalone' ? <Icon name="chevron-right" size={16} className={styles.icon} /> : null}
    </RouterLink>
  );
}
