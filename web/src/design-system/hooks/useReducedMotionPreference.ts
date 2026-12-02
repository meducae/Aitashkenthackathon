import { useSyncExternalStore } from 'react';

import { prefersReducedMotion } from '../motion';

const QUERY = '(prefers-reduced-motion: reduce)';

function subscribe(onChange: () => void): () => void {
  const media = typeof window.matchMedia === 'function' ? window.matchMedia(QUERY) : null;
  media?.addEventListener('change', onChange);
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-reduced-motion'] });
  return () => {
    media?.removeEventListener('change', onChange);
    observer.disconnect();
  };
}

/**
 * Live reduced-motion preference for JavaScript-driven motion: true when the OS asks for it or the user's setting
 * sets html[data-reduced-motion="true"] (read by `prefersReducedMotion` in ../motion). CSS motion already follows the
 * --tz-motion-* tokens, which drop to 0 ms under the same two conditions. Without a DOM it reports no preference.
 */
export function useReducedMotionPreference(): boolean {
  return useSyncExternalStore(subscribe, prefersReducedMotion, () => false);
}
