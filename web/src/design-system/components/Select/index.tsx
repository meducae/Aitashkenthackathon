import type { ReactNode } from 'react';
import {
  Button as AriaButton,
  ListBox,
  ListBoxItem,
  Popover,
  Select as AriaSelect,
  SelectValue,
  Text,
  type SelectProps as AriaSelectProps,
} from 'react-aria-components';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { FieldDescription, FieldErrorMessage, FieldLabel } from '../Field';
import { resolveInvalid } from '../Field/resolveInvalid';
import fieldStyles from '../Field/Field.module.css';
import listStyles from '../Field/Listbox.module.css';

export interface SelectOption {
  id: string;
  label: string;
  description?: string;
  isDisabled?: boolean;
}

export interface SelectProps
  extends Omit<AriaSelectProps<SelectOption>, 'children' | 'className' | 'style' | 'items' | 'validationBehavior'> {
  label: ReactNode;
  options: readonly SelectOption[];
  description?: ReactNode;
  errorMessage?: ReactNode;
  className?: string;
}

/** Pick one of a short, known list. For long or searchable lists use ComboBox. */
export function Select({ label, options, description, errorMessage, placeholder, className, isInvalid, ...props }: SelectProps) {
  const t = useTranslations('ds.select');
  return (
    <AriaSelect
      {...props}
      placeholder={placeholder ?? t('placeholder')}
      isInvalid={resolveInvalid(isInvalid, errorMessage)}
      validationBehavior="aria"
      className={cx(fieldStyles.field, className)}
    >
      <FieldLabel isRequired={props.isRequired}>{label}</FieldLabel>
      <FieldDescription>{description}</FieldDescription>
      <FieldErrorMessage>{errorMessage}</FieldErrorMessage>
      <AriaButton className={cx(fieldStyles.input, listStyles.trigger)}>
        {/* The trigger names the choice only; an option's description belongs in the list, not after the label. */}
        <SelectValue className={listStyles.value}>
          {({ isPlaceholder, selectedText, defaultChildren }) => (isPlaceholder ? defaultChildren : selectedText)}
        </SelectValue>
        <Icon name="chevron-down" size={16} className={listStyles.caret} />
      </AriaButton>
      <Popover className={listStyles.popover}>
        <ListBox items={options} className={listStyles.listbox}>
          {(option) => (
            <ListBoxItem id={option.id} textValue={option.label} isDisabled={option.isDisabled} className={listStyles.option}>
              <Text slot="label">{option.label}</Text>
              {option.description ? (
                <Text slot="description" className={listStyles.optionDescription}>
                  {option.description}
                </Text>
              ) : null}
            </ListBoxItem>
          )}
        </ListBox>
      </Popover>
    </AriaSelect>
  );
}
