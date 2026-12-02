import { Icon } from '../../design-system/icons/Icon'
import { landing } from '../../content'
import { formatDate, formatNumber } from '../../lib/format'
import { Sparkline } from './Sparkline'
import { columnUnit, factValue, hostOf, num, rangeDays, seriesRows, type PublicHighlight } from './publicData'

/**
 * The strip of observed series under the hero: each item's latest published value, a sparkline over its period, the
 * class badge, the period and the source link. Only observed highlights reach this component (the API serves no
 * other class here); an item whose result lacks the values is left out.
 */
export function Ticker({ items }: { items: PublicHighlight[] }) {
  const cards = items.flatMap((item) => {
    const view = tickerView(item)
    return view ? [{ item, view }] : []
  })
  if (cards.length === 0) return null
  return (
    <section className="lp-ticker" aria-label={landing.tickerLabel}>
      <ul className="lp-ticker__list">
        {cards.map(({ item, view }, i) => (
          <li key={`${item.kind}-${i}`} className="lp-tick">
            <div className="lp-tick__head">
              <span className="lp-chip lp-chip--observed">
                <Icon name="eye" size={12} />
                {item.data_class_label}
              </span>
              <span className="lp-tick__period">
                {formatDate(item.period_start)} – {formatDate(item.period_end)}
              </span>
            </div>
            <p className="lp-tick__name">{view.name}</p>
            <p className="lp-tick__value">
              <span className="lp-num">{view.value}</span>
              <span className="lp-tick__unit">{view.unit}</span>
            </p>
            <p className="lp-tick__note">{view.note}</p>
            <Sparkline values={view.line} band={view.band} label={view.sparkLabel} />
            <p className="lp-tick__source">
              Manba:{' '}
              <a href={item.source_url} target="_blank" rel="noreferrer noopener">
                {hostOf(item.source_url)}
              </a>
            </p>
          </li>
        ))}
      </ul>
    </section>
  )
}

interface TickerView {
  name: string
  value: string
  unit: string
  note: string
  line: (number | null)[]
  band?: [number | null, number | null][]
  sparkLabel: string
}

function tickerView(item: PublicHighlight): TickerView | null {
  const name = item.title_uz.split(':')[0]
  const rows = seriesRows(item.result)
  if (item.kind === 'sugar_daily_range') {
    const days = rangeDays(item.result)
    const last = days.at(-1)
    if (!last) return null
    const unit = columnUnit(item.result, 'value_min') ?? ''
    const min = String(last.value_min)
    const max = String(last.value_max)
    const value = Number(min) === Number(max) ? formatNumber(min, 0) : `${formatNumber(min, 0)} – ${formatNumber(max, 0)}`
    const observed = (r: (typeof rows)[number]) => Number(r.observations ?? 0) > 0
    return {
      name,
      value,
      unit,
      note: `Kunlik minimal–maksimal, ${formatDate(String(last.period))} · ${formatNumber(Number(last.entities ?? 0))} sotuvchi`,
      line: rows.map((r) => (observed(r) ? num(r.value_min) : null)),
      band: rows.map((r) => (observed(r) ? [num(r.value_min), num(r.value_max)] : [null, null])),
      sparkLabel: `${name}: kunlik minimal narx, ${formatDate(item.period_start)} – ${formatDate(item.period_end)}`,
    }
  }
  if (item.kind === 'usd_uzs') {
    const last = factValue(item.result, 'last_value')
    const date = factValue(item.result, 'last_date')
    if (typeof last !== 'number') return null
    const unit = item.result.facts?.find((f) => f.name === 'last_value')?.unit ?? ''
    return {
      name,
      value: formatNumber(last, 2),
      unit,
      note: typeof date === 'string' ? `Rasmiy kurs, ${formatDate(date)}` : 'Rasmiy kurs',
      line: rows.map((r) => num(r.value)),
      sparkLabel: `${name}, ${formatDate(item.period_start)} – ${formatDate(item.period_end)}`,
    }
  }
  return null
}
