import { ToggleButton, ToggleButtonGroup } from 'react-aria-components';

import { cx } from '../../cx';
import { Icon } from '../../icons/Icon';
import type { IconName } from '../../icons/registry';
import styles from './SegmentedControl.module.css';

export interface SegmentOption<T extends string> {
  id: T;
  label: string;
  icon?: IconName;
}

export interface SegmentedControlProps<T extends string> {
  /** Accessible name of the group ("Koʻrinish", "Zichlik"). */
  label: string;
  options: readonly SegmentOption<T>[];
  value: T;
  onChange: (value: T) => void;
  isDisabled?: boolean;
  size?: 'md' | 'sm';
  /** Icons only, for a tight toolbar. The labels remain as the accessible names and tooltips. */
  hideLabels?: boolean;
  className?: string;
}

/**
 * Switch between a few views of the same content (Jadval / Grafik, Qulay / Zich). Exactly one segment is
 * always selected; it is a radio group to assistive technology. Not for navigation and not for filters
 * that submit.
 */
export function SegmentedControl<T extends string>({
  label,
  options,
  value,
  onChange,
  isDisabled,
  size = 'md',
  hideLabels = false,
  className,
}: SegmentedControlProps<T>) {
  return (
    <ToggleButtonGroup
      aria-label={label}
      selectionMode="single"
      disallowEmptySelection
      selectedKeys={[value]}
      onSelectionChange={(keys) => {
        const next = options.find((option) => keys.has(option.id));
        if (next && next.id !== value) onChange(next.id);
      }}
      isDisabled={isDisabled}
      className={cx(styles.group, className)}
      data-size={size}
    >
      {options.map((option) => (
        <ToggleButton
          key={option.id}
          id={option.id}
          className={styles.segment}
          {...(hideLabels ? { 'aria-label': option.label } : {})}
          {...(hideLabels ? { title: option.label } : {})}
        >
          {option.icon ? <Icon name={option.icon} size={16} /> : null}
          {hideLabels ? null : <span>{option.label}</span>}
        </ToggleButton>
      ))}
    </ToggleButtonGroup>
  );
}
