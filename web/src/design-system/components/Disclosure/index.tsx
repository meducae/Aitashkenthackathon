import type { ReactNode } from 'react';
import { Button as AriaButton, Disclosure as AriaDisclosure, DisclosurePanel, Heading } from 'react-aria-components';

import { cx } from '../../cx';
import { Icon } from '../../icons/Icon';
import styles from './Disclosure.module.css';

export interface DisclosureProps {
  /** The trigger's text: a heading that says what opens ("Qoʻshimcha shartlar", "Nega?"). */
  title: ReactNode;
  children: ReactNode;
  defaultExpanded?: boolean;
  isExpanded?: boolean;
  onExpandedChange?: (isExpanded: boolean) => void;
  headingLevel?: 2 | 3 | 4 | 5;
  className?: string;
}

/**
 * Show-more for secondary detail: full legal text, the reasoning behind an agent step, rule details.
 * The trigger is a real button (aria-expanded) inside a heading; focus stays on it when it opens.
 * Never wrap decision-critical content (risks, totals, limits, expiry) in a Disclosure.
 */
export function Disclosure({ title, children, defaultExpanded, isExpanded, onExpandedChange, headingLevel = 3, className }: DisclosureProps) {
  return (
    <AriaDisclosure
      defaultExpanded={defaultExpanded}
      isExpanded={isExpanded}
      onExpandedChange={onExpandedChange}
      className={cx(styles.disclosure, className)}
    >
      <Heading level={headingLevel} className={styles.heading}>
        <AriaButton slot="trigger" className={styles.trigger}>
          <Icon name="chevron-right" size={16} className={styles.caret} />
          <span>{title}</span>
        </AriaButton>
      </Heading>
      <DisclosurePanel className={styles.panel}>{children}</DisclosurePanel>
    </AriaDisclosure>
  );
}
