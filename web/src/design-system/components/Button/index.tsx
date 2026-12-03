import type { ReactNode, Ref } from 'react';
import { Button as AriaButton, ProgressBar, type ButtonProps as AriaButtonProps } from 'react-aria-components';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import type { IconName } from '../../icons/registry';
import { Spinner } from '../Spinner';
import styles from './Button.module.css';
import { useAriaBusy } from './useAriaBusy';

export type ButtonVariant = 'primary' | 'secondary' | 'tertiary' | 'danger' | 'buy' | 'sell' | 'ai';
export type ButtonSize = 'md' | 'sm';

export interface ButtonProps extends Omit<AriaButtonProps, 'children' | 'className' | 'style' | 'isPending'> {
  /** Name the effect ("Hisobotni yuklab olish"), not "OK". */
  children: ReactNode;
  /**
   * primary: the one main action of a view. danger: irreversible or destructive effects. buy and sell: a trade
   * ticket's two sides. ai: an action the agent will carry out.
   */
  variant?: ButtonVariant;
  /** md follows the density control height (44 px comfortable); sm is 32 px for dense tables. */
  size?: ButtonSize;
  /**
   * Waiting for the backend: the button keeps focus, ignores presses, shows progress, sets aria-busy and is
   * announced as busy. Success is shown only after the response, never optimistically.
   */
  isLoading?: boolean;
  iconStart?: IconName;
  iconEnd?: IconName;
  fullWidth?: boolean;
  className?: string;
  ref?: Ref<HTMLButtonElement>;
}

export function Button({
  children,
  variant = 'secondary',
  size = 'md',
  isLoading = false,
  iconStart,
  iconEnd,
  fullWidth = false,
  className,
  ref,
  ...props
}: ButtonProps) {
  const t = useTranslations('ds');
  const id = useAriaBusy(isLoading, props.id);
  const iconSize = size === 'sm' ? 16 : 20;
  return (
    <AriaButton
      {...props}
      id={id}
      ref={ref}
      isPending={isLoading}
      className={cx(styles.button, fullWidth && styles.fullWidth, className)}
      data-variant={variant}
      data-size={size}
    >
      {isLoading ? (
        // React Aria links this progress bar into the button's busy announcement.
        <ProgressBar isIndeterminate aria-label={t('pending')} className={styles.progress}>
          <Spinner size={iconSize} />
        </ProgressBar>
      ) : iconStart ? (
        <Icon name={iconStart} size={iconSize} />
      ) : null}
      <span className={styles.label}>{children}</span>
      {iconEnd ? <Icon name={iconEnd} size={iconSize} /> : null}
    </AriaButton>
  );
}
