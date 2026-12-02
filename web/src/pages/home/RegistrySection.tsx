import type { CSSProperties } from 'react'
import { Icon } from '../../design-system/icons/Icon'
import { landing } from '../../content'
import { formatDate, formatNumber } from '../../lib/format'
import { RevealLines } from './motion'
import { useInViewOnce } from './useInViewOnce'
import { hostOf, type PublicRegistryCoverage } from './publicData'

/**
 * The goods of the essential-goods registry (Registry B) with the coverage of each in the current snapshot. Counts
 * only observed datasets (the API excludes synthetic and simulated data); a good without one says so in words and
 * with a glyph, never by colour alone.
 */
export function RegistrySection({ coverage }: { coverage: PublicRegistryCoverage }) {
  const [gridRef, seen] = useInViewOnce<HTMLUListElement>()
  if (coverage.items.length === 0) return null
  const observed = coverage.items.filter((i) => i.coverage === 'observed').length
  return (
    <section className="lp-section lp-registry" aria-labelledby="registry-title">
      <header className="lp-section__head">
        <p className="eyebrow">{landing.registry.eyebrow}</p>
        <RevealLines id="registry-title" className="lp-h2" lines={[coverage.title_uz]} />
        <p className="lp-lede">{landing.registry.lede}</p>
        <p className="lp-meta">
          <span className="lp-count">
            <strong className="lp-num">{formatNumber(observed)}</strong> / {formatNumber(coverage.items.length)} tovar
            kuzatilmoqda
          </span>
          {coverage.legal_basis && <span>{coverage.legal_basis}</span>}
          {coverage.source_url && (
            <span>
              Manba:{' '}
              <a href={coverage.source_url} target="_blank" rel="noreferrer noopener">
                {hostOf(coverage.source_url)}
              </a>
            </span>
          )}
        </p>
      </header>
      <ul ref={gridRef} className="lp-registry__grid" data-reveal={seen ? 'in' : 'out'}>
        {coverage.items.map((item, i) => {
          const on = item.coverage === 'observed'
          return (
            <li key={item.entry_id} className="lp-good" data-coverage={item.coverage} style={{ '--i': i } as CSSProperties}>
              <p className="lp-good__pos lp-num">{String(item.position).padStart(2, '0')}</p>
              <h3 className="lp-good__name">{item.name_uz}</h3>
              <p className="lp-good__status">
                <Icon name={on ? 'eye' : 'eye-off'} size={16} />
                {on ? landing.registry.observed : landing.registry.notObserved}
              </p>
              {on && item.datasets.length > 0 && (
                <ul className="lp-good__datasets">
                  {item.datasets.map((d) => (
                    <li key={d}>{d}</li>
                  ))}
                </ul>
              )}
              {item.latest_observation && (
                <p className="lp-good__latest">Oxirgi kuzatuv: {formatDate(item.latest_observation)}</p>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
