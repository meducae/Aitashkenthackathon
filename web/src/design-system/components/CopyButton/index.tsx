import { useEffect, useState } from 'react';

import { useAnnouncer } from '../../hooks/useAnnouncer';
import { useTranslations } from '../../i18n';
import { IconButton } from '../IconButton';

export interface CopyButtonProps {
  /** The exact text placed on the clipboard (a trace id, a full hash). Never a confidential value. */
  value: string;
  /** Accessible name naming what is copied: "Xeshdan nusxa olish". */
  label: string;
  size?: 'md' | 'sm';
}

type CopyState = 'idle' | 'copied' | 'failed';

/** Copies a value and announces the outcome politely; the icon turns into a check for two seconds. */
export function CopyButton({ value, label, size = 'sm' }: CopyButtonProps) {
  const t = useTranslations('ds');
  const announce = useAnnouncer();
  const [state, setState] = useState<CopyState>('idle');

  useEffect(() => {
    if (state === 'idle') return;
    const timer = setTimeout(() => setState('idle'), 2000);
    return () => clearTimeout(timer);
  }, [state]);

  const copy = async () => {
    try {
      if (!navigator.clipboard) throw new Error('Clipboard API unavailable');
      await navigator.clipboard.writeText(value);
      setState('copied');
      announce(t('copied'));
    } catch {
      setState('failed');
      announce(t('copyFailed'), { politeness: 'assertive' });
    }
  };

  return (
    <IconButton
      label={label}
      icon={state === 'copied' ? 'check' : 'copy'}
      size={size}
      variant="tertiary"
      onPress={copy}
    />
  );
}
