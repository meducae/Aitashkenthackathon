import { useId, useLayoutEffect } from 'react';

/**
 * React Aria's Button filters `aria-busy` out of its DOM props, so the attribute is set on the rendered element,
 * found by id. Returns the id to give the button (the caller's own id when it has one). The caller's ref is
 * passed straight through, untouched.
 */
export function useAriaBusy(isBusy: boolean, ownId?: string): string {
  const generatedId = useId();
  const id = ownId ?? generatedId;

  useLayoutEffect(() => {
    const element = document.getElementById(id);
    if (!element) return;
    if (isBusy) element.setAttribute('aria-busy', 'true');
    else element.removeAttribute('aria-busy');
  }, [id, isBusy]);

  return id;
}
