import type { ReactNode, Ref } from 'react';
import { Input, TextField as AriaTextField, type TextFieldProps as AriaTextFieldProps } from 'react-aria-components';

import { cx } from '../../cx';
import { FieldDescription, FieldErrorMessage, FieldLabel } from '../Field';
import { resolveInvalid } from '../Field/resolveInvalid';
import fieldStyles from '../Field/Field.module.css';

export interface TextFieldProps
  extends Omit<AriaTextFieldProps, 'children' | 'className' | 'style' | 'validationBehavior'> {
  label: ReactNode;
  /** A hint shown under the label and linked to the input (aria-describedby). */
  description?: ReactNode;
  /** Shown and linked while present; marks the field invalid unless `isInvalid` says otherwise. */
  errorMessage?: ReactNode;
  placeholder?: string;
  className?: string;
  inputRef?: Ref<HTMLInputElement>;
}

/**
 * Single-line text input. Order: label, description, error, input (the error sits above the control so it is
 * met before typing). Validation is ARIA-only: no browser bubbles; errors come from the form or the backend.
 */
export function TextField({ label, description, errorMessage, placeholder, className, inputRef, isInvalid, ...props }: TextFieldProps) {
  return (
    <AriaTextField
      {...props}
      isInvalid={resolveInvalid(isInvalid, errorMessage)}
      validationBehavior="aria"
      className={cx(fieldStyles.field, className)}
    >
      <FieldLabel isRequired={props.isRequired}>{label}</FieldLabel>
      <FieldDescription>{description}</FieldDescription>
      <FieldErrorMessage>{errorMessage}</FieldErrorMessage>
      <Input ref={inputRef} className={fieldStyles.input} placeholder={placeholder} />
    </AriaTextField>
  );
}
