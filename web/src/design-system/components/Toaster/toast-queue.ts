import type { StatusTone } from '../../icons/statusIcons';

export interface ToastInput {
  tone?: StatusTone;
  title: string;
  description?: string;
  /** Milliseconds before it hides itself; null keeps it until dismissed. Ignored for critical toasts. */
  durationMs?: number | null;
}

export interface ToastItem {
  id: string;
  tone: StatusTone;
  title: string;
  description?: string;
  durationMs: number | null;
}

export const DEFAULT_TOAST_DURATION_MS = 6000;
export const MAX_TOASTS = 4;

export function createToast(input: ToastInput, id: string): ToastItem {
  const tone = input.tone ?? 'info';
  // An error must not disappear before it has been read: critical toasts stay until someone dismisses them.
  const durationMs = tone === 'critical' ? null : input.durationMs === undefined ? DEFAULT_TOAST_DURATION_MS : input.durationMs;
  return { id, tone, title: input.title, description: input.description, durationMs };
}

/** Appends a toast. Over capacity, the oldest non-critical toasts go first; critical ones are never dropped. */
export function enqueueToast(list: readonly ToastItem[], toast: ToastItem, max = MAX_TOASTS): ToastItem[] {
  const next = [...list, toast];
  while (next.length > max) {
    const oldestQuiet = next.findIndex((item) => item.tone !== 'critical');
    if (oldestQuiet === -1) break;
    next.splice(oldestQuiet, 1);
  }
  return next;
}

export function dismissToast(list: readonly ToastItem[], id: string): ToastItem[] {
  return list.filter((item) => item.id !== id);
}
