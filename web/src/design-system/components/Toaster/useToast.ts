import { createContext, useContext } from 'react';

import type { ToastInput } from './toast-queue';

export interface ToastApi {
  /** Shows a toast and returns its id. Toasts confirm what the backend already did; never optimistic success. */
  show(input: ToastInput): string;
  dismiss(id: string): void;
}

/** Provided by ToastProvider (./index.tsx). In its own module so that file exports components only. */
export const ToastContext = createContext<ToastApi | null>(null);

export function useToast(): ToastApi {
  const api = useContext(ToastContext);
  if (!api) throw new Error('useToast() needs a <ToastProvider> above it.');
  return api;
}
