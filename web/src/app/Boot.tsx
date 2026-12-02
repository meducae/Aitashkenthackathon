import { Suspense, type ReactNode } from 'react'

/** Suspense boundary for lazily loaded app roots (login, workspace): a blank canvas while the code loads. */
export function Boot({ children }: { children: ReactNode }) {
  return <Suspense fallback={<div className="ws-boot" role="status" aria-label="Yuklanmoqda" />}>{children}</Suspense>
}
