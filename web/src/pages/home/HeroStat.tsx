import type { CSSProperties } from 'react'
import { formatDate, formatPercent } from '../../lib/format'
import { SlidingNumber } from './motion'
import { factValue, hostOf, itemOf, useHighlights } from './publicData'

/**
 * The hero's headline figure: the `headline` highlight of GET /public/highlights (observed data only), with its
 * class label, the exact measure, the matched period and the source link. Not rendered without that item.
 */
export function HeroStat() {
  const { data } = useHighlights()
  const item = itemOf(data, 'headline')
  const change = item ? factValue(item.result, 'change_pct') : null
  if (!item || typeof change !== 'number') return null
  const sellers = factValue(item.result, 'sellers')
  const verb = change < 0 ? 'pasaydi' : change > 0 ? 'oshdi' : 'o‘zgarmadi'
  const product = item.title_uz.split(':')[0]
  const host = hostOf(item.source_url)
  return (
    <aside
      className="hero-stat reveal-item"
      style={{ '--r': 'var(--reveal-actions, 1)' } as CSSProperties}
      aria-label="Kuzatilgan ma’lumotdan ko‘rsatkich"
    >
      <p className="hero-stat__meta">
        <span className="lp-chip lp-chip--observed">{item.data_class_label}</span>
        <span>{product}</span>
      </p>
      <p className="hero-stat__figure">
        <SlidingNumber text={formatPercent(Math.abs(change), 2, false)} />
        <span className="hero-stat__verb">{verb}</span>
      </p>
      <p className="hero-stat__note">
        E’lon qilingan kunlik minimal narx{typeof sellers === 'number' ? `, bir xil ${sellers} sotuvchi medianasi` : ''}:{' '}
        {formatDate(item.period_start)} – {formatDate(item.period_end)}. Manba:{' '}
        <a href={item.source_url} target="_blank" rel="noreferrer noopener">
          {host}
        </a>
      </p>
    </aside>
  )
}
