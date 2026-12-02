import { Icon } from '../../design-system/icons/Icon'
import { engines, enginesHead } from '../../content'
import { RevealLines } from './motion'

/** WHAT / WHY / WHERE / WHAT IF: the four engines of directive 04. Copy only, so it is a moment of stillness. */
export function EnginesSection() {
  return (
    <section className="lp-section lp-engines" aria-labelledby="engines-title">
      <header className="lp-section__head">
        <p className="eyebrow">{enginesHead.eyebrow}</p>
        <RevealLines id="engines-title" className="lp-h2" lines={[enginesHead.title]} />
      </header>
      <ol className="lp-engines__grid">
        {engines.map((e) => (
          <li key={e.code} className="lp-engine">
            <span className="lp-engine__icon">
              <Icon name={e.icon} size={24} />
            </span>
            <p className="lp-engine__code">{e.code}</p>
            <h3 className="lp-engine__title">{e.title}</h3>
            <p className="lp-engine__body">{e.body}</p>
          </li>
        ))}
      </ol>
      <p className="lp-note">
        <Icon name="info" size={16} />
        {enginesHead.note}
      </p>
    </section>
  )
}
