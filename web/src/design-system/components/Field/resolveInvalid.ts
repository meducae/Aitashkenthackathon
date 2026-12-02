import type { ReactNode } from 'react';

/** Whether a field shows as invalid: explicit `isInvalid` wins, otherwise the presence of an error message. */
export function resolveInvalid(isInvalid: boolean | undefined, errorMessage: ReactNode): boolean {
  return isInvalid ?? (errorMessage !== undefined && errorMessage !== null && errorMessage !== '');
}
