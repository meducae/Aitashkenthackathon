import type { ReactNode } from 'react';

import { Icon, type IconName } from '../../icons/Icon';
import { ProductIcon, type ProductIconName } from '../../icons/ProductIcon';
import { isProductIcon } from '../../icons/product-glyphs';
import { StatePanel } from '../StatePanel';

export interface EmptyStateProps {
  /** What is missing: "Hozircha hisobot yoʻq". */
  title: ReactNode;
  /** Why that is normal, in one or two sentences. Never sample numbers. */
  description: ReactNode;
  /** One real next action (Button or Link to a built route). */
  action?: ReactNode;
  icon?: IconName | ProductIconName;
  /** A decorative image (its URL) shown instead of the icon; it is hidden from assistive technology. */
  illustration?: string;
  /** 1 only when the empty state is the whole page (the 404). */
  headingLevel?: 1 | 2 | 3;
  className?: string;
}

/** An empty list or region: what is missing, why that is fine, what to do next. */
export function EmptyState({
  title,
  description,
  action,
  icon = 'inbox',
  illustration,
  headingLevel = 2,
  className,
}: EmptyStateProps) {
  const glyph = isProductIcon(icon) ? <ProductIcon name={icon} size={40} /> : <Icon name={icon} size={40} />;
  const visual = illustration ? <img src={illustration} alt="" width={96} height={96} /> : glyph;
  return (
    <StatePanel visual={visual} title={title} headingLevel={headingLevel} actions={action} className={className}>
      <p>{description}</p>
    </StatePanel>
  );
}
