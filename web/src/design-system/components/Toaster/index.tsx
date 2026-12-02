import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { STATUS_ICON } from '../../icons/statusIcons';
import { IconButton } from '../IconButton';
import { VisuallyHidden } from '../VisuallyHidden';
import { createToast, dismissToast, enqueueToast, type ToastInput, type ToastItem } from './toast-queue';
import styles from './Toaster.module.css';
import { ToastContext, type ToastApi } from './useToast';

export type { ToastInput };

/** Holds the toast queue and renders the live regions. Mount it once, near the app root. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextId = useRef(0);
  const dismiss = useCallback((id: string) => setToasts((list) => dismissToast(list, id)), []);
  const api = useMemo<ToastApi>(
    () => ({
      show(input) {
        nextId.current += 1;
        const toast = createToast(input, `tz-toast-${nextId.current}`);
        setToasts((list) => enqueueToast(list, toast));
        return toast.id;
      },
      dismiss,
    }),
    [dismiss],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <ToastRegion toasts={toasts} onDismiss={dismiss} />
    </ToastContext.Provider>
  );
}

/** Polite live region for routine toasts; critical toasts go to role="alert". Neither moves focus. */
function ToastRegion({ toasts, onDismiss }: { toasts: ToastItem[]; onDismiss: (id: string) => void }) {
  return (
    <div className={styles.region}>
      <div role="alert" className={styles.stack}>
        {toasts.filter((toast) => toast.tone === 'critical').map((toast) => (
          <ToastCard key={toast.id} toast={toast} onDismiss={onDismiss} />
        ))}
      </div>
      <div role="status" aria-live="polite" className={styles.stack}>
        {toasts.filter((toast) => toast.tone !== 'critical').map((toast) => (
          <ToastCard key={toast.id} toast={toast} onDismiss={onDismiss} />
        ))}
      </div>
    </div>
  );
}

function ToastCard({ toast, onDismiss }: { toast: ToastItem; onDismiss: (id: string) => void }) {
  const t = useTranslations('ds');
  // Hovering or focusing a toast pauses its timer (WCAG 2.2.1); leaving restarts the full duration.
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (toast.durationMs === null || paused) return;
    const timer = setTimeout(() => onDismiss(toast.id), toast.durationMs);
    return () => clearTimeout(timer);
  }, [toast.durationMs, toast.id, paused, onDismiss]);

  return (
    <div
      className={styles.toast}
      data-tone={toast.tone}
      onPointerEnter={() => setPaused(true)}
      onPointerLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setPaused(false);
      }}
    >
      <Icon name={STATUS_ICON[toast.tone]} size={20} className={styles.icon} />
      <div className={styles.body}>
        <p className={styles.title}>
          <VisuallyHidden>{`${t(`notice.${toast.tone}`)}: `}</VisuallyHidden>
          {toast.title}
        </p>
        {toast.description ? <p className={styles.description}>{toast.description}</p> : null}
      </div>
      <IconButton label={t('toast.dismiss')} icon="close" size="sm" showTooltip={false} onPress={() => onDismiss(toast.id)} />
    </div>
  );
}
