import { useState, type ReactNode } from 'react';

import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { Button } from '../Button';
import { DialogFrame } from '../Dialog/DialogFrame';
import { Notice } from '../Notice';
import styles from './ConfirmDialog.module.css';

/** Resolve with nothing to close; resolve with `{ ok: false }` to stay open with a message; a rejection does the same. */
export interface ConfirmFailure {
  ok: false;
  message?: ReactNode;
}

function isFailure(result: unknown): result is ConfirmFailure {
  return typeof result === 'object' && result !== null && 'ok' in result && result.ok === false;
}

export interface ConfirmDialogProps {
  /** The question: "Skriningni oʻchirasizmi?" */
  title: ReactNode;
  /** One plain sentence stating the consequence, placed directly above the action. */
  consequence: ReactNode;
  /** Optional key terms repeated before the decision (a DescriptionList). */
  details?: ReactNode;
  /** Names the effect: "Skriningni oʻchirish", "Hisobotni yuborish". Never "OK" or "Ha". */
  confirmLabel: string;
  cancelLabel?: string;
  /** danger for revoking, declining and other destructive effects. */
  tone?: 'primary' | 'danger';
  /** Adds "Bu amalni ortga qaytarib boʻlmaydi." */
  irreversible?: boolean;
  isOpen: boolean;
  onOpenChange: (isOpen: boolean) => void;
  /**
   * Runs the action against the backend. While it is pending the dialog is locked (no Esc, no outside click,
   * no cancel) and the confirm button is busy. Success is only what the backend confirms: the dialog closes
   * when this resolves, and the caller shows the result.
   */
  onConfirm: () => Promise<ConfirmFailure | void>;
}

/** Confirmation for irreversible and binding actions (sign, revoke, authorize, decline). */
export function ConfirmDialog({
  title,
  consequence,
  details,
  confirmLabel,
  cancelLabel,
  tone = 'primary',
  irreversible = false,
  isOpen,
  onOpenChange,
  onConfirm,
}: ConfirmDialogProps) {
  const t = useTranslations('ds');
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<ReactNode | null>(null);

  const changeOpen = (next: boolean) => {
    if (pending) return;
    if (!next) setFailure(null);
    onOpenChange(next);
  };

  const confirm = async () => {
    if (pending) return;
    setPending(true);
    setFailure(null);
    try {
      const result: unknown = await onConfirm();
      if (isFailure(result)) {
        setFailure(result.message ?? t('confirm.failed'));
        return;
      }
      onOpenChange(false);
    } catch {
      setFailure(t('confirm.failed'));
    } finally {
      setPending(false);
    }
  };

  // No autofocus on the confirm button: the dialog itself takes focus, so Enter cannot confirm by accident.
  return (
    <DialogFrame
      placement="center"
      role="alertdialog"
      size="md"
      title={title}
      isOpen={isOpen}
      onOpenChange={changeOpen}
      isDismissable={false}
      isLocked={pending}
      icon={
        <span data-tone={tone} className={styles.emblemGlyph}>
          <Icon name={tone === 'danger' ? 'warning' : 'signature'} size={32} />
        </span>
      }
      footer={
        <>
          <Button variant="secondary" isDisabled={pending} onPress={() => changeOpen(false)}>
            {cancelLabel ?? t('cancel')}
          </Button>
          <Button variant={tone} isLoading={pending} onPress={confirm}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className={styles.content}>
        {details}
        {failure ? <Notice tone="critical">{failure}</Notice> : null}
        <p className={styles.consequence}>
          {consequence}
          {irreversible ? <strong className={styles.irreversible}> {t('confirm.irreversible')}</strong> : null}
        </p>
      </div>
    </DialogFrame>
  );
}
