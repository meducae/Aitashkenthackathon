import { Suspense, type ReactNode } from 'react'
import { Skeleton } from '../../design-system/components/Skeleton'

/** Suspense boundary for a lazily loaded workspace page: a skeleton in the page's geometry while its code loads. */
export function LazyPage({ children }: { children: ReactNode }) {
  return (
    <Suspense
      fallback={
        <div role="status" aria-label="Sahifa yuklanmoqda" style={{ display: 'grid', gap: 'var(--tz-space-3)' }}>
          <Skeleton shape="block" height="3rem" width="40%" />
          <Skeleton shape="block" height="18rem" />
        </div>
      }
    >
      {children}
    </Suspense>
  )
}
