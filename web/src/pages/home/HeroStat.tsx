import type { CSSProperties } from 'react'
import { formatDate } from '../../lib/format'
import { SlidingNumber } from './motion'
import { evidenceHref, factValue, formatSpan, hostOf, isNumber, itemOf, limitationsOf, subjectOf, useHighlights } from './publicData'

/**
 * The hero's figure: the `headline` item of GET /public/highlights, a current number over its exact window. The value
 * is the API's `shown` string (never formatted here), with its class, window, "holati" date, source, evidence link and
 * limitations. Not rendered without a current headline: the API never makes a stale series the headline, and the page
 * does not either.
 */
export function HeroStat() {
  const { data } = useHighlights()
  const item = itemOf(data, 'headline')
  if (!item || !isNumber(item) || item.stale) return null
  const value = factValue(item.result, 'number')
  const verb = typeof value !== 'number' ? null : value < 0 ? 'pasaydi' : value > 0 ? 'oshdi' : 'o‘zgarmadi'
  const product = subjectOf(item)
  const asOf = item.as_of ?? item.period_end
  const limits = limitationsOf(item)
  // One accessible reading of the figure: the sign is carried by the verb, the digits themselves are hidden.
  const label = `${product}: so‘nggi 4 haftada ${verb ? `${item.shown.replace(/^[+−-]/, '')} ${verb}` : item.shown}`
  return (
    <aside
      className="hero-stat reveal-item"
      style={{ '--r': 'var(--reveal-actions, 1)' } as CSSProperties}
      aria-label="Joriy ko‘rsatkich"
    >
      <p className="hero-stat__meta">
        <span className="lp-chip lp-chip--observed">{item.data_class_label}</span>
        <span>{product}</span>
      </p>
      <p className="hero-stat__figure">
        <SlidingNumber text={item.shown} label={label} />
        {verb && (
          <span className="hero-stat__verb" aria-hidden="true">
            {verb}
          </span>
        )}
      </p>
      <p className="hero-stat__note">
        Birja kotirovkasi, so‘nggi 4 hafta: {formatSpan(item.period_start, asOf)} haftalari · holati: {formatDate(asOf)}
      </p>
      <p className="hero-stat__note">
        Manba:{' '}
        <a href={item.source_url} target="_blank" rel="noreferrer noopener">
          {hostOf(item.source_url)}
        </a>{' '}
        · <a href={evidenceHref(item.number_id)}>Isbot va qayta hisob</a>
      </p>
      {limits.length > 0 && (
        <details className="hero-stat__limits">
          <summary>Cheklovlar ({limits.length})</summary>
          <ul>
            {limits.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </details>
      )}
    </aside>
  )
}
