import { useState, type CSSProperties } from 'react'
import { hero as copy, pipeline } from '../content'
import { IntroExperience } from '../intro/IntroExperience'
import { Link } from '../components/Link'

const reveal = (key: string) => ({ '--r': `var(--reveal-${key}, 1)` }) as CSSProperties

export function HomePage() {
  // Elements in state (callback refs) so the intro effect starts once both exist.
  const [hero, setHero] = useState<HTMLElement | null>(null)
  const [slot, setSlot] = useState<HTMLDivElement | null>(null)

  return (
    <main id="main">
      <section ref={setHero} className="hero" aria-labelledby="hero-title">
        <IntroExperience host={hero} slot={slot} />
        <div ref={setSlot} className="hero__slot" aria-hidden="true" />
        <div className="hero__content">
          <p className="eyebrow reveal-item" style={reveal('eyebrow')}>
            {copy.eyebrow}
          </p>
          <h1 id="hero-title" className="hero__title" tabIndex={-1}>
            {copy.titleLines.map((line, i) => (
              <span key={line} className="line-mask">
                <span className="line reveal-line" style={reveal(`line${i + 1}`)}>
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
        </div>
      </section>

      <section id="jarayon" className="section pipeline" aria-labelledby="pipeline-title">
        <header className="section__head">
          <p className="eyebrow">Jarayon</p>
          <h2 id="pipeline-title">Kuzatuvdan dalilgacha besh bosqich.</h2>
          <p className="section__lede">
            Kirish animatsiyasidagi har bir holat shu bosqichlardan biri. Hisob-kitob tushuntiriladi va har bir natija asl
            kuzatuv satriga qaytariladi.
          </p>
        </header>
        <ol className="pipeline__list">
          {pipeline.map((step) => (
            <li key={step.code} className="pipeline__step">
              <span className="pipeline__code">{step.code}</span>
              <h3>{step.title}</h3>
              <p>{step.body}</p>
            </li>
          ))}
        </ol>
      </section>
    </main>
  )
}
