import type { ReactNode } from 'react';
import { FieldError, Label, Text } from 'react-aria-components';

import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { VisuallyHidden } from '../VisuallyHidden';
import styles from './Field.module.css';

/**
 * Shared parts of every form field. Placed inside a React Aria field (TextField, NumberField, Select …),
 * they are wired up automatically: the label names the control, and the description and the error are
 * linked through aria-describedby (the error only while the field is invalid).
 */

export interface FieldLabelProps {
  children: ReactNode;
  isRequired?: boolean;
  /** Extra words for screen readers only, e.g. the unit (", tonna") shown visually as a suffix. */
  srSuffix?: string;
}

/** The required marker is a visible word; assistive technology gets "required" from aria-required instead. */
export function FieldLabel({ children, isRequired = false, srSuffix }: FieldLabelProps) {
  const t = useTranslations('ds');
  return (
    <Label className={styles.label}>
      {children}
      {srSuffix ? <VisuallyHidden>{srSuffix}</VisuallyHidden> : null}
      {isRequired ? (
        <span className={styles.required} aria-hidden="true">
          {t('required')}
        </span>
      ) : null}
    </Label>
  );
}

export function FieldDescription({ children }: { children?: ReactNode }) {
  if (children === undefined || children === null || children === '') return null;
  return (
    <Text slot="description" className={styles.description}>
      {children}
    </Text>
  );
}

/** Rendered by React Aria only while the field is invalid; the octagon keeps the error readable without colour. */
export function FieldErrorMessage({ children }: { children?: ReactNode }) {
  return (
    <FieldError className={styles.error}>
      <Icon name="critical" size={16} className={styles.errorIcon} />
      <span>{children}</span>
    </FieldError>
  );
}
