import type { ReactNode } from 'react';
import { Radio, RadioGroup as AriaRadioGroup, type RadioGroupProps as AriaRadioGroupProps } from 'react-aria-components';

import { cx } from '../../cx';
import { FieldDescription, FieldErrorMessage, FieldLabel } from '../Field';
import { resolveInvalid } from '../Field/resolveInvalid';
import fieldStyles from '../Field/Field.module.css';
import styles from './RadioGroup.module.css';

export interface RadioOption {
  value: string;
  label: ReactNode;
  description?: ReactNode;
  isDisabled?: boolean;
}

export interface RadioGroupProps extends Omit<AriaRadioGroupProps, 'children' | 'className' | 'style' | 'validationBehavior'> {
  /** The question, read as the group's name (e.g. "M500 ham boʻladimi?"). */
  label: ReactNode;
  options: readonly RadioOption[];
  description?: ReactNode;
  errorMessage?: ReactNode;
  /** Large, bordered options for clarification questions on touch screens. */
  variant?: 'plain' | 'cards';
  className?: string;
}

/** One answer from a few visible options; arrow keys move between them, Tab leaves the group. */
export function RadioGroup({
  label,
  options,
  description,
  errorMessage,
  variant = 'plain',
  className,
  isInvalid,
  ...props
}: RadioGroupProps) {
  return (
    <AriaRadioGroup
      {...props}
      isInvalid={resolveInvalid(isInvalid, errorMessage)}
      validationBehavior="aria"
      className={cx(fieldStyles.field, className)}
    >
      <FieldLabel isRequired={props.isRequired}>{label}</FieldLabel>
      <FieldDescription>{description}</FieldDescription>
      <FieldErrorMessage>{errorMessage}</FieldErrorMessage>
      <div className={styles.options} data-variant={variant} data-orientation={props.orientation ?? 'vertical'}>
        {options.map((option) => (
          <Radio key={option.value} value={option.value} isDisabled={option.isDisabled} className={styles.radio}>
            <span className={styles.circle} aria-hidden="true" />
            <span className={styles.text}>
              <span>{option.label}</span>
              {option.description ? <span className={styles.description}>{option.description}</span> : null}
            </span>
          </Radio>
        ))}
      </div>
    </AriaRadioGroup>
  );
}
