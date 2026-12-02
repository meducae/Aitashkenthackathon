import type { ReactNode } from 'react';
import {
  Button as AriaButton,
  ComboBox as AriaComboBox,
  Group,
  Input,
  ListBox,
  ListBoxItem,
  Popover,
  Text,
  type ComboBoxProps as AriaComboBoxProps,
} from 'react-aria-components';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { FieldDescription, FieldErrorMessage, FieldLabel } from '../Field';
import { resolveInvalid } from '../Field/resolveInvalid';
import fieldStyles from '../Field/Field.module.css';
import listStyles from '../Field/Listbox.module.css';
import type { SelectOption } from '../Select';
import { matchesSearch } from './matchesSearch';

export interface ComboBoxProps
  extends Omit<
    AriaComboBoxProps<SelectOption>,
    'children' | 'className' | 'style' | 'items' | 'defaultItems' | 'defaultFilter' | 'validationBehavior'
  > {
  label: ReactNode;
  options: readonly SelectOption[];
  description?: ReactNode;
  errorMessage?: ReactNode;
  placeholder?: string;
  className?: string;
}

/**
 * Searchable choice from a long list (commodities, regions). Filtering folds Uzbek apostrophe variants and case,
 * so "gʻalla", "g'alla" and "G‘ALLA" all match.
 */
export function ComboBox({ label, options, description, errorMessage, placeholder, className, isInvalid, ...props }: ComboBoxProps) {
  const t = useTranslations('ds.comboBox');
  return (
    <AriaComboBox
      {...props}
      defaultItems={options}
      defaultFilter={matchesSearch}
      allowsEmptyCollection
      isInvalid={resolveInvalid(isInvalid, errorMessage)}
      validationBehavior="aria"
      className={cx(fieldStyles.field, className)}
    >
      <FieldLabel isRequired={props.isRequired}>{label}</FieldLabel>
      <FieldDescription>{description}</FieldDescription>
      <FieldErrorMessage>{errorMessage}</FieldErrorMessage>
      <Group className={fieldStyles.group}>
        <Input className={fieldStyles.groupInput} placeholder={placeholder} />
        <AriaButton aria-label={t('showOptions')} className={fieldStyles.groupButton}>
          <Icon name="chevron-down" size={16} />
        </AriaButton>
      </Group>
      <Popover className={listStyles.popover}>
        <ListBox
          className={listStyles.listbox}
          renderEmptyState={() => <p className={listStyles.empty}>{t('noResults')}</p>}
        >
          {(option: SelectOption) => (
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
    </AriaComboBox>
  );
}
