import type { ReactNode, Ref } from 'react';
import {
  Button as AriaButton,
  Group,
  Input,
  NumberField as AriaNumberField,
  type NumberFieldProps as AriaNumberFieldProps,
} from 'react-aria-components';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { FieldDescription, FieldErrorMessage, FieldLabel } from '../Field';
import { resolveInvalid } from '../Field/resolveInvalid';
import fieldStyles from '../Field/Field.module.css';

export interface NumberFieldProps extends Omit<AriaNumberFieldProps, 'children' | 'className' | 'style' | 'validationBehavior'> {
  label: ReactNode;
  description?: ReactNode;
  errorMessage?: ReactNode;
  placeholder?: string;
  /** Unit or currency shown as a suffix ("t", "soʻm") and added to the accessible name ("Miqdor, t"). */
  unit?: string;
  /** Plus and minus buttons, for small counts. Off for amounts, where steppers only get in the way. */
  showSteppers?: boolean;
  className?: string;
  inputRef?: Ref<HTMLInputElement>;
}

/**
 * Locale-aware number input (React Aria parses and formats per locale: "1 250,5" in uz, "1,250.5" in en).
 * Its value is a JS number for input convenience only; convert to the API's exact decimal string at the form
 * boundary and never compute authoritative totals from it.
 */
export function NumberField({
  label,
  description,
  errorMessage,
  placeholder,
  unit,
  showSteppers = false,
  className,
  inputRef,
  isInvalid,
  ...props
}: NumberFieldProps) {
  const t = useTranslations('ds.numberField');
  return (
    <AriaNumberField
      {...props}
      isInvalid={resolveInvalid(isInvalid, errorMessage)}
      validationBehavior="aria"
      className={cx(fieldStyles.field, className)}
    >
      <FieldLabel isRequired={props.isRequired} srSuffix={unit ? `, ${unit}` : undefined}>
        {label}
      </FieldLabel>
      <FieldDescription>{description}</FieldDescription>
      <FieldErrorMessage>{errorMessage}</FieldErrorMessage>
      <Group className={fieldStyles.group}>
        {showSteppers ? (
          <AriaButton slot="decrement" aria-label={t('decrement')} className={fieldStyles.groupButton}>
            <Icon name="minus" size={16} />
          </AriaButton>
        ) : null}
        <Input ref={inputRef} className={fieldStyles.groupInput} placeholder={placeholder} />
        {unit ? (
          <span className={fieldStyles.unit} aria-hidden="true">
            {unit}
          </span>
        ) : null}
        {showSteppers ? (
          <AriaButton slot="increment" aria-label={t('increment')} className={fieldStyles.groupButton}>
            <Icon name="plus" size={16} />
          </AriaButton>
        ) : null}
      </Group>
    </AriaNumberField>
  );
}
