import { Label, Radio, RadioGroup } from 'react-aria-components';

import { cx } from '../../cx';
import styles from './ChoiceChips.module.css';

export interface ChoiceChip {
  id: string;
  label: string;
}

export interface ChoiceChipsProps {
  label: string;
  options: readonly ChoiceChip[];
  value: string | null;
  onChange: (value: string) => void;
  /** Accessible label only, for a group whose name is already on screen. */
  hideLabel?: boolean;
  className?: string;
}

/**
 * One choice from a short visible list: every option in view, one press to pick. Use it instead of a Select when the
 * list fits on screen, because a person should see what is on offer before opening anything.
 */
export function ChoiceChips({ label, options, value, onChange, hideLabel = false, className }: ChoiceChipsProps) {
  return (
    <RadioGroup
      aria-label={hideLabel ? label : undefined}
      orientation="horizontal"
      value={value}
      onChange={onChange}
      className={cx(styles.group, className)}
    >
      {hideLabel ? null : <Label className={styles.label}>{label}</Label>}
      <div className={styles.chips}>
        {options.map((option) => (
          <Radio key={option.id} value={option.id} className={styles.chip}>
            {option.label}
          </Radio>
        ))}
      </div>
    </RadioGroup>
  );
}
