import { useEffect, useRef } from 'react'
import { landing } from '../../content'
import { formatDate } from '../../lib/format'
import { EnginesSection } from './EnginesSection'
import { PriceStory } from './PriceStory'
import { RegistrySection } from './RegistrySection'
import { TeaserSection } from './TeaserSection'
import { Ticker } from './Ticker'
import { hostOf, itemOf, itemsOf, useHighlights, useRegistryCoverage, useSimulationTeaser } from './publicData'

/**
 * Everything below the hero, as one lazily loaded chunk. Every number comes from GET /api/v1/public/*; a section
 * whose data is missing or empty is not rendered. Observed sections come first; the simulation teaser has its own
 * section after them, never beside an observed figure.
 */
export default function LandingSections() {
  const highlights = useHighlights()
  const coverage = useRegistryCoverage()
  const teaser = useSimulationTeaser()

  const items = highlights.data?.items ?? []
  const ticker = items.filter((i) => i.kind !== 'headline')
  const story = itemsOf(highlights.data, 'sugar_daily_range')[0]
  const headline = itemOf(highlights.data, 'headline')

  useScrollToHashWhenReady(highlights.isSuccess && coverage.isFetched)

  // One line per source and subject; the full-period series wins over the headline drawn from it.
  const sources = [
    ...[...ticker, ...(headline ? [headline] : [])].map((i) => ({
      url: i.source_url,
      what: i.title_uz.split(':')[0],
      from: i.period_start as string | null,
      to: i.period_end as string | null,
    })),
    ...(coverage.data?.source_url && coverage.data.items.length > 0
      ? [{ url: coverage.data.source_url, what: coverage.data.title_uz, from: null, to: null }]
      : []),
  ].filter((s, i, all) => all.findIndex((o) => o.url === s.url && o.what === s.what) === i)

  return (
    <div className="lp-sections">
      {ticker.length > 0 && <Ticker items={ticker} />}
      {story && <PriceStory item={story} headline={headline} />}
      {coverage.data && <RegistrySection coverage={coverage.data} />}
      <EnginesSection />
      {teaser.data && <TeaserSection teaser={teaser.data} />}
      {sources.length > 0 && (
        <section className="lp-section lp-sources" aria-labelledby="sources-title">
          <h2 id="sources-title" className="lp-h3">
            {landing.sources}
          </h2>
          <ul>
            {sources.map((s) => (
              <li key={s.url + s.what}>
                <a href={s.url} target="_blank" rel="noreferrer noopener">
                  {hostOf(s.url)}
                </a>
                <span>
                  {s.what}
                  {s.from && s.to ? ` · ${formatDate(s.from)} – ${formatDate(s.to)}` : ''}
                </span>
              </li>
            ))}
          </ul>
          <p className="lp-sources__note">
            Manbalar faqat ma’lumot manbasi sifatida ko‘rsatiladi. Ushbu sayt ularning va davlat organlarining xizmati
            emas.
          </p>
        </section>
      )}
    </div>
  )
}

/** A deep link to a data section (/#kuzatuv) can only scroll once the section exists, after its data arrived. */
function useScrollToHashWhenReady(ready: boolean) {
  const done = useRef(false)
  useEffect(() => {
    if (!ready || done.current) return
    done.current = true
    const id = window.location.hash.slice(1)
    if (!id) return
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView())
  }, [ready])
}
