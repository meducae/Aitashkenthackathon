import { useId, type ReactNode } from 'react';
import { Checkbox as AriaCheckbox, type CheckboxProps as AriaCheckboxProps } from 'react-aria-components';

import { cx } from '../../cx';
import styles from './Checkbox.module.css';

export interface CheckboxProps extends Omit<AriaCheckboxProps, 'children' | 'className' | 'style' | 'validationBehavior'> {
  children: ReactNode;
  /** Secondary line under the label, linked with aria-describedby. */
  description?: ReactNode;
  className?: string;
}

/** A single yes/no choice or one item of a CheckboxGroup. Supports the indeterminate (mixed) state. */
export function Checkbox({ children, description, className, ...props }: CheckboxProps) {
  const descriptionId = useId();
  return (
    <AriaCheckbox
      {...props}
      validationBehavior="aria"
      aria-describedby={description ? descriptionId : props['aria-describedby']}
      className={cx(styles.checkbox, className)}
    >
      {({ isSelected, isIndeterminate }) => (
        <>
          <span className={styles.box} aria-hidden="true">
            <svg viewBox="0 0 16 16" width={16} height={16} fill="none" stroke="currentColor" strokeWidth={2.25}>
              {isIndeterminate ? <path d="M4 8h8" strokeLinecap="round" /> : null}
              {isSelected && !isIndeterminate ? (
                <path d="m3.5 8.5 3 3 6-7" strokeLinecap="round" strokeLinejoin="round" />
              ) : null}
            </svg>
          </span>
          <span className={styles.text}>
            <span className={styles.label}>{children}</span>
            {description ? (
              <span id={descriptionId} className={styles.description}>
                {description}
              </span>
            ) : null}
          </span>
        </>
      )}
    </AriaCheckbox>
  );
}
