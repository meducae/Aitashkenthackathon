import { useEffect } from 'react'
import { Outlet, useLocation } from 'react-router'
import { PRODUCT_NAME } from './content'
import { SiteFooter, SiteHeader } from './components/SiteChrome'

/** Public pages (intro home, methodology, design kit) with the intro's dark theme, header and footer. */
export default function App() {
  const { pathname, hash } = useLocation()
  const route = pathname.replace(/\/$/, '')
  const isMethod = route === '/metodologiya'
  const isDesign = route === '/dizayn'

  useEffect(() => {
    document.title = isMethod
      ? `Metodologiya · ${PRODUCT_NAME}`
      : isDesign
        ? `Dizayn to‘plami · ${PRODUCT_NAME}`
        : `${PRODUCT_NAME} · Raqobat tahlili`
  }, [isMethod, isDesign])

  // Deep links (/#jarayon): the section exists only after render, so scroll once the page has rendered.
  useEffect(() => {
    const raw = hash.slice(1)
    if (!raw) return
    let id = raw
    try {
      id = decodeURIComponent(raw)
    } catch {
      /* malformed escape (e.g. #50%): use it as written */
    }
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView())
  }, [hash, pathname])

  return (
    <>
      <a className="skip-link" href="#main">
        Asosiy mazmunga o‘tish
      </a>
      <SiteHeader />
      <Outlet />
      <SiteFooter />
    </>
  )
}
