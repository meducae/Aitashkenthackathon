import type { ReactElement, ReactNode } from 'react';
import { Dialog as AriaDialog, DialogTrigger, Heading, Modal, ModalOverlay } from 'react-aria-components';

import { useTranslations } from '../../i18n';
import { IconButton } from '../IconButton';
import styles from './Dialog.module.css';

type Slot = ReactNode | ((close: () => void) => ReactNode);

export interface DialogFrameProps {
  /** Visible title; it also names the dialog for assistive technology. */
  title: ReactNode;
  children: Slot;
  /** Action row: buttons naming their effect. */
  footer?: Slot;
  /** A React Aria trigger (Button). Omit when the dialog is controlled with isOpen. */
  trigger?: ReactElement;
  isOpen?: boolean;
  defaultOpen?: boolean;
  onOpenChange?: (isOpen: boolean) => void;
  /** Clicking outside closes. Off for binding decisions. */
  isDismissable?: boolean;
  /** Esc and the close button stop working, e.g. while a request is in flight. */
  isLocked?: boolean;
  role?: 'dialog' | 'alertdialog';
  size?: 'sm' | 'md' | 'lg';
  placement: 'center' | 'side';
  /** A round emblem above the title (confirmations): the dialog then centres its title and actions. */
  icon?: ReactNode;
}

const render = (slot: Slot, close: () => void) => (typeof slot === 'function' ? slot(close) : slot);

/**
 * Shared modal frame for Dialog and Drawer: React Aria traps focus inside, moves it into the dialog on open,
 * closes on Esc (unless locked) and returns focus to the trigger on close.
 */
export function DialogFrame({
  title,
  children,
  footer,
  trigger,
  isOpen,
  defaultOpen,
  onOpenChange,
  isDismissable = true,
  isLocked = false,
  role = 'dialog',
  size = 'md',
  placement,
  icon,
}: DialogFrameProps) {
  const t = useTranslations('ds');
  const state = trigger ? {} : { isOpen, defaultOpen, onOpenChange };
  const overlay = (
    <ModalOverlay
      {...state}
      isDismissable={isDismissable && !isLocked}
      isKeyboardDismissDisabled={isLocked}
      className={styles.overlay}
      data-placement={placement}
    >
      <Modal className={styles.modal} data-placement={placement} data-size={size} data-emblem={icon ? '' : undefined}>
        <AriaDialog role={role} className={styles.dialog}>
          {({ close }) => (
            <>
              <header className={styles.header}>
                {icon ? <span className={styles.emblem}>{icon}</span> : null}
                <Heading slot="title" className={styles.title}>
                  {title}
                </Heading>
                {isLocked ? null : (
                  <IconButton
                    label={placement === 'side' ? t('drawer.close') : t('close')}
                    icon="close"
                    size="sm"
                    showTooltip={false}
                    onPress={close}
                  />
                )}
              </header>
              <div className={styles.body}>{render(children, close)}</div>
              {footer ? <footer className={styles.footer}>{render(footer, close)}</footer> : null}
            </>
          )}
        </AriaDialog>
      </Modal>
    </ModalOverlay>
  );

  if (!trigger) return overlay;
  return (
    <DialogTrigger isOpen={isOpen} defaultOpen={defaultOpen} onOpenChange={onOpenChange}>
      {trigger}
      {overlay}
    </DialogTrigger>
  );
}
