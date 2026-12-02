import type { CSSProperties } from 'react'
import { PRODUCT_CODE, PRODUCT_NAME, footer, nav } from '../content'
import { useInRouterContext, useLocation } from 'react-router'
import { Link } from './Link'
import './SiteChrome.css'

function RoutedHeader() {
  const { pathname } = useLocation()
  return <HeaderView path={pathname} />
}

export function SiteHeader() {
  return useInRouterContext() ? <RoutedHeader /> : <HeaderView path={window.location.pathname} />
}

function HeaderView({ path }: { path: string }) {
  return (
    <header className="site-header reveal-item" style={{ '--r': 'var(--reveal-nav, 1)' } as CSSProperties}>
      <Link href="/" className="wordmark" aria-label={`${PRODUCT_NAME}, bosh sahifa`}>
        <span className="wordmark__name">{PRODUCT_NAME}</span>
        {/* A plain label, not a bordered box (directive 05). */}
        <span className="wordmark__label">{PRODUCT_CODE}</span>
      </Link>
      <nav aria-label="Asosiy">
        <ul className="site-nav">
          {nav.map((item) => (
            <li key={item.href}>
              <Link href={item.href} aria-current={item.href === path ? 'page' : undefined}>
                {item.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  )
}

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <p>{footer.disclaimer}</p>
      <p>
        {footer.emblemCredit}{' '}
        <a href="https://commons.wikimedia.org/wiki/File:Emblem_of_Uzbekistan.svg" rel="noreferrer" target="_blank">
          Manba
        </a>
      </p>
    </footer>
  )
}
