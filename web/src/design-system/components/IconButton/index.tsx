import type { Ref } from 'react';
import { Button as AriaButton, ProgressBar, type ButtonProps as AriaButtonProps } from 'react-aria-components';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import type { IconName } from '../../icons/registry';
import buttonStyles from '../Button/Button.module.css';
import { useAriaBusy } from '../Button/useAriaBusy';
import { Spinner } from '../Spinner';
import { Tooltip } from '../Tooltip';
import styles from './IconButton.module.css';

export interface IconButtonProps
  extends Omit<AriaButtonProps, 'children' | 'className' | 'style' | 'isPending' | 'aria-label' | 'aria-labelledby'> {
  /** Required accessible name; also shown as a hover and focus tooltip. */
  label: string;
  icon: IconName;
  variant?: 'secondary' | 'tertiary' | 'danger';
  size?: 'md' | 'sm';
  isLoading?: boolean;
  /** Off for buttons whose meaning is shown elsewhere (a dismiss button beside its own title). */
  showTooltip?: boolean;
  className?: string;
  ref?: Ref<HTMLButtonElement>;
}

/** Icon-only button. Never without a label: `label` is required by the type and becomes aria-label. */
export function IconButton({
  label,
  icon,
  variant = 'tertiary',
  size = 'md',
  isLoading = false,
  showTooltip = true,
  className,
  ref,
  ...props
}: IconButtonProps) {
  const t = useTranslations('ds');
  const id = useAriaBusy(isLoading, props.id);
  const iconSize = size === 'sm' ? 16 : 20;
  const button = (
    <AriaButton
      {...props}
      id={id}
      ref={ref}
      aria-label={label}
      isPending={isLoading}
      className={cx(buttonStyles.button, styles.iconButton, className)}
      data-variant={variant}
      data-size={size}
    >
      {isLoading ? (
        <ProgressBar isIndeterminate aria-label={t('pending')} className={buttonStyles.progress}>
          <Spinner size={iconSize} />
        </ProgressBar>
      ) : (
        <Icon name={icon} size={iconSize} />
      )}
    </AriaButton>
  );
  return showTooltip ? <Tooltip content={label}>{button}</Tooltip> : button;
}
