import { lazy, Suspense } from 'react'

// The icon sheet is large; load it only on /dizayn so the home page and intro stay light.
const DesignPage = lazy(() => import('./DesignPage').then((m) => ({ default: m.DesignPage })))

export function DesignPageLazy() {
  return (
    <Suspense fallback={<main id="main" className="page" />}>
      <DesignPage />
    </Suspense>
  )
}
