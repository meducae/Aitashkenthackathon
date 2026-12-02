import type { AnchorHTMLAttributes, MouseEvent } from 'react'
import { useInRouterContext, useNavigate } from 'react-router'

type LinkProps = AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }

function isPlainLeftClick(e: MouseEvent<HTMLAnchorElement>, target?: string): boolean {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return false
  return !target || target === '_self'
}

function scrollAfterNavigation(url: URL, samePath: boolean) {
  if (url.hash) {
    requestAnimationFrame(() => document.getElementById(url.hash.slice(1))?.scrollIntoView({ behavior: 'smooth' }))
  } else if (!samePath) {
    window.scrollTo(0, 0)
  }
}

function RoutedLink({ href, onClick, ...rest }: LinkProps) {
  const navigate = useNavigate()
  const handle = (e: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(e)
    if (!isPlainLeftClick(e, rest.target)) return
    const url = new URL(href, window.location.href)
    if (url.origin !== window.location.origin) return
    e.preventDefault()
    const samePath = url.pathname === window.location.pathname
    navigate(url.pathname + url.search + url.hash)
    scrollAfterNavigation(url, samePath)
  }
  return <a href={href} onClick={handle} {...rest} />
}

/**
 * In-app link for the public pages: client-side navigation inside the router, a plain anchor outside it (the
 * intro's own tests render the home page without a router, and must keep passing unchanged).
 */
export function Link(props: LinkProps) {
  return useInRouterContext() ? <RoutedLink {...props} /> : <a {...props} />
}
