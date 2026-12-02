import { lazy, Suspense, useEffect } from 'react'
import { PRODUCT_NAME } from './content'
import { SiteFooter, SiteHeader } from './components/SiteChrome'
import { HomePage } from './pages/HomePage'
import { MethodPage } from './pages/MethodPage'
import { usePathname } from './router'

// The icon sheet is large; load it only on /dizayn so the home page and intro stay light.
const DesignPage = lazy(() => import('./pages/DesignPage').then((m) => ({ default: m.DesignPage })))

export default function App() {
  const path = usePathname()
  const route = path.replace(/\/$/, '')
  const isMethod = route === '/metodologiya'
  const isDesign = route === '/dizayn'

  useEffect(() => {
    document.title = isMethod
      ? `Metodologiya · ${PRODUCT_NAME}`
      : isDesign
        ? `Dizayn to‘plami · ${PRODUCT_NAME}`
        : `${PRODUCT_NAME} · Raqobat tahlili`
  }, [isMethod, isDesign])

  // Deep links (/#jarayon): the section only exists after the first render, so the browser's own
  // fragment scroll at load finds nothing. Scroll once the page has rendered.
  useEffect(() => {
    const raw = window.location.hash.slice(1)
    if (!raw) return
    let id = raw
    try {
      id = decodeURIComponent(raw)
    } catch {
      /* malformed escape (e.g. #50%): use it as written */
    }
    document.getElementById(id)?.scrollIntoView()
  }, [])

  return (
    <>
      <a className="skip-link" href="#main">
        Asosiy mazmunga o‘tish
      </a>
      <SiteHeader />
      {isMethod ? <MethodPage /> : isDesign ? (
        <Suspense fallback={<main id="main" className="page" />}>
          <DesignPage />
        </Suspense>
      ) : (
        <HomePage />
      )}
      <SiteFooter />
    </>
  )
}
