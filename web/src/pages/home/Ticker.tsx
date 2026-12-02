import { Icon } from '../../design-system/icons/Icon'
import { landing } from '../../content'
import { formatDate, formatNumber } from '../../lib/format'
import { Sparkline } from './Sparkline'
import {
  evidenceHref,
  factValue,
  formatSpan,
  hostOf,
  limitationsOf,
  num,
  seriesRows,
  subjectOf,
  type PublicHighlight,
} from './publicData'

type Shown = PublicHighlight & { number_id: string; shown: string }

/**
 * The current numbers under the hero: one card per weekly exchange quote (its 4-week change), the CBU base rate with
 * the sharp-swing threshold it sets, and the official USD/UZS rate while it is current. Each card prints the API's
 * `shown` string with its "holati" date, source, evidence link and limitations; a stale quote is labelled with its
 * date and never reads as current.
 */
export function Ticker({ items, freshness }: { items: Shown[]; freshness?: string | null }) {
  if (items.length === 0) return null
  return (
    <section id="kuzatuv" className="lp-ticker" aria-labelledby="ticker-title">
      <div className="lp-ticker__head">
        <h2 id="ticker-title" className="lp-h3">
          {landing.ticker.title}
        </h2>
        <p className="lp-ticker__lede">
          {landing.ticker.lede}
          {freshness ? ` Ma’lumotlar holati: ${formatDate(freshness)}.` : ''}
        </p>
      </div>
      <ul className="lp-ticker__list">
        {items.map((item) => (
          <TickCard key={item.number_id} item={item} />
        ))}
      </ul>
    </section>
  )
}

function TickCard({ item }: { item: Shown }) {
  const asOf = item.as_of ?? item.period_end
  const limits = limitationsOf(item)
  const rows = seriesRows(item.result)
  const name = item.kind === 'exchange_quote' ? item.title_uz : subjectOf(item)
  const swing = item.kind === 'cbu_base_rate' ? swingRule(item) : null
  return (
    <li className="lp-tick" data-kind={item.kind} data-stale={item.stale || undefined}>
      <div className="lp-tick__head">
        <span className="lp-chip lp-chip--observed">
          <Icon name="eye" size={12} />
          {item.data_class_label}
        </span>
        {item.stale ? (
          <span className="lp-chip lp-chip--stale">
            <Icon name="history" size={12} />
            Eskirgan · holati: {formatDate(asOf)}
          </span>
        ) : (
          <span className="lp-tick__period">holati: {formatDate(asOf)}</span>
        )}
      </div>
      <p className="lp-tick__name">{name}</p>
      <p className="lp-tick__value">
        <span className="lp-num">{item.shown}</span>
        <span className="lp-tick__unit">{unitNote(item)}</span>
      </p>
      <p className="lp-tick__note">{note(item, asOf)}</p>
      <Sparkline values={rows.map((r) => num(r.value))} label={`${name}: ${formatSpan(item.period_start, item.period_end)}`} />
      {swing && (
        <p className="lp-tick__rule">
          {swing.text}{' '}
          {swing.url && (
            <a href={swing.url} target="_blank" rel="noreferrer noopener">
              {swing.clause || hostOf(swing.url)}
            </a>
          )}
        </p>
      )}
      <p className="lp-tick__source">
        Manba:{' '}
        <a href={item.source_url} target="_blank" rel="noreferrer noopener">
          {hostOf(item.source_url)}
        </a>{' '}
        · <a href={evidenceHref(item.number_id)}>Isbot</a>
      </p>
      {(limits.length > 0 || swing?.definition) && (
        <details className="lp-tick__limits">
          <summary>Cheklovlar va izoh</summary>
          {swing?.definition && (
            <blockquote>
              «{swing.definition}» ({swing.clause})
            </blockquote>
          )}
          <ul>
            {limits.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </details>
      )}
    </li>
  )
}

function unitNote(item: Shown): string {
  if (item.kind === 'exchange_quote') return '4 haftada'
  if (item.kind === 'usd_uzs') return '1 AQSh dollari uchun'
  return ''
}

function note(item: Shown, asOf: string): string {
  if (item.kind === 'exchange_quote') {
    const end = factValue(item.result, 'end_value')
    const last = typeof end === 'string' || typeof end === 'number' ? `Oxirgi kotirovka: ${formatNumber(end, 2)}. ` : ''
    return `${last}Haftalar: ${formatSpan(item.period_start, asOf)}.`
  }
  if (item.kind === 'cbu_base_rate') {
    const since = factValue(item.result, 'value_date')
    return typeof since === 'string' ? `${formatDate(since)} dan amal qiladi.` : 'Amaldagi stavka.'
  }
  return `Rasmiy kurs, ${formatDate(asOf)}.`
}

/** The sharp-swing rule of Nizom (VMQ-716) whose threshold is this rate, from the item's facts. */
function swingRule(item: Shown): { text: string; clause: string; url: string; definition: string } | null {
  const days = factValue(item.result, 'swing_window_days')
  const comparison = factValue(item.result, 'swing_comparison')
  if (typeof days !== 'number' || typeof comparison !== 'string') return null
  const op = comparison === '>=' ? '≥' : comparison === '>' ? '>' : comparison
  const text = `Keskin narx tebranishi: ${formatNumber(days)} kun ichida o‘sish ${op} ${item.shown}.`
  const str = (name: string) => {
    const v = factValue(item.result, name)
    return typeof v === 'string' ? v : ''
  }
  return { text, clause: str('swing_clause'), url: str('swing_source_url'), definition: str('swing_definition') }
}
