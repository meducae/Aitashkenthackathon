import { lazy, Suspense, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { hero as copy } from '../content'
import { IntroExperience } from '../intro/IntroExperience'
import { Link } from '../components/Link'
import { useHasQueryClient } from './home/hasQueryClient'
import './home/landing.css'

// Everything below the hero (data sections, charts, icons) is a separate chunk: the index stays light for the intro.
const LandingSections = lazy(() => import('./home/LandingSections'))
// The hero figure and the data readers too: it needs the API's answer before it can show anything, and the intro
// plays for longer than the chunk takes to load.
const HeroStat = lazy(() => import('./home/HeroStat').then((m) => ({ default: m.HeroStat })))

const reveal = (key: string) => ({ '--r': `var(--reveal-${key}, 1)` }) as CSSProperties

/** The still of the emblem's final pose (rendered from the same engine) the dark stage dissolves into. */
const EMBLEM_STILL = '/emblem/emblem-still-1024.webp'

export function HomePage() {
  // Elements in state (callback refs) so the intro effect starts once both exist.
  const [hero, setHero] = useState<HTMLElement | null>(null)
  const heroNode = useRef<HTMLElement | null>(null)
  const [slot, setSlot] = useState<HTMLDivElement | null>(null)
  // Data needs the app's QueryClientProvider; the intro's own tests render the bare page without it.
  const withData = useHasQueryClient()

  // When the intro does not play (repeat visit, deep link, no WebGL), the headline still arrives with a short kinetic
  // entrance. Read once after the intro's own layout effect (children run first) has set html[data-intro].
  useLayoutEffect(() => {
    if (hero && !document.documentElement.dataset.intro) heroNode.current?.setAttribute('data-entrance', '')
  }, [hero])

  return (
    <main id="main" className="landing public-light">
      <section
        ref={(el) => {
          heroNode.current = el
          setHero(el)
        }}
        className="hero landing-hero"
        aria-labelledby="hero-title"
      >
        <IntroExperience host={hero} slot={slot} />
        <div ref={setSlot} className="hero__slot" aria-hidden="true">
          <img className="landing-emblem" src={EMBLEM_STILL} alt="" decoding="async" fetchPriority="low" />
        </div>
        <div className="hero__content">
          <p className="eyebrow reveal-item" style={reveal('eyebrow')}>
            {copy.eyebrow}
          </p>
          <h1 id="hero-title" className="hero__title" tabIndex={-1}>
            {copy.titleLines.map((line, i) => (
              <span key={line} className="line-mask">
                <span className="line reveal-line" style={{ ...reveal(`line${i + 1}`), '--n': i } as CSSProperties}>
                  {line}
                </span>
              </span>
            ))}
          </h1>
          <p className="hero__lede reveal-item" style={reveal('lede')}>
            {copy.lede}
          </p>
          <div className="hero__actions reveal-item" style={reveal('actions')}>
            <Link href={copy.primary.href} className="button button--primary">
              {copy.primary.label}
              <span aria-hidden="true">→</span>
            </Link>
            <Link href={copy.secondary.href} className="button button--ghost">
              {copy.secondary.label}
            </Link>
          </div>
          {withData && (
            <Suspense fallback={null}>
              <HeroStat />
            </Suspense>
          )}
        </div>
      </section>

      {withData && (
        <Suspense fallback={null}>
          <LandingSections />
        </Suspense>
      )}
    </main>
  )
}
