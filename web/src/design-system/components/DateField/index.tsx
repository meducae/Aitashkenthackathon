import type { ReactNode } from 'react';
import {
  DateField as AriaDateField,
  DateInput,
  DateSegment,
  type DateFieldProps as AriaDateFieldProps,
  type DateValue,
} from 'react-aria-components';

import { cx } from '../../cx';
import { FieldDescription, FieldErrorMessage, FieldLabel } from '../Field';
import { resolveInvalid } from '../Field/resolveInvalid';
import fieldStyles from '../Field/Field.module.css';

export interface DateFieldProps<T extends DateValue>
  extends Omit<AriaDateFieldProps<T>, 'children' | 'className' | 'style' | 'validationBehavior'> {
  label: ReactNode;
  description?: ReactNode;
  errorMessage?: ReactNode;
  className?: string;
}

/**
 * Locale-aware date (or date and time) entry with typed segments, from @internationalized/date values:
 * CalendarDate for dates, ZonedDateTime with "Asia/Tashkent" for deadlines. Segment order follows the locale; a "/"
 * date separator is shown as "." so dates read dd.mm.yyyy.
 */
export function DateField<T extends DateValue>({ label, description, errorMessage, className, isInvalid, ...props }: DateFieldProps<T>) {
  return (
    <AriaDateField
      {...props}
      isInvalid={resolveInvalid(isInvalid, errorMessage)}
      validationBehavior="aria"
      className={cx(fieldStyles.field, className)}
    >
      <FieldLabel isRequired={props.isRequired}>{label}</FieldLabel>
      <FieldDescription>{description}</FieldDescription>
      <FieldErrorMessage>{errorMessage}</FieldErrorMessage>
      <DateInput className={cx(fieldStyles.group, fieldStyles.segments)}>
        {(segment) => (
          <DateSegment segment={segment} className={fieldStyles.segment}>
            {/* The workspace locale (en-FI) separates dates with "/"; Uzbek usage is dd.mm.yyyy, as lib/format prints. */}
            {({ type, text }) => (type === 'literal' && text === '/' ? '.' : text)}
          </DateSegment>
        )}
      </DateInput>
    </AriaDateField>
  );
}
