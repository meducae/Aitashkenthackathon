import { lazy, Suspense } from 'react'
import { Icon } from '../../design-system/icons/Icon'
import { landing } from '../../content'
import { formatNumber } from '../../lib/format'
import { RevealLines } from './motion'
import { useInViewOnce } from './useInViewOnce'
import { seriesRows, type PublicSimulationTeaser } from './publicData'

const TeaserChart = lazy(() => import('./TeaserChart'))

/**
 * The simulation teaser: only from GET /public/simulation-teaser, in its own section, under its own label on every
 * element that carries a number. It is never placed beside observed figures.
 */
export function TeaserSection({ teaser }: { teaser: PublicSimulationTeaser }) {
  const [ref, near] = useInViewOnce<HTMLElement>('800px 0px')
  const rows = seriesRows(teaser.result)
  const facts = (teaser.result.facts ?? []).filter((f) => typeof f.value === 'number')
  if (rows.length < 2 && facts.length === 0) return null
  return (
    <section ref={ref} className="lp-section lp-teaser" aria-labelledby="teaser-title" data-class={teaser.data_class}>
      <div className="lp-teaser__panel">
        <p className="lp-sim-label" role="note">
          <Icon name="diagram" size={16} />
          <strong>{landing.teaser.eyebrow}</strong>
          <span>{teaser.label_uz}</span>
        </p>
        <header className="lp-section__head">
          <RevealLines id="teaser-title" className="lp-h2" lines={[landing.teaser.title]} />
          <p className="lp-lede">{landing.teaser.lede}</p>
          <p className="lp-meta">
            <span>Ssenariy: {teaser.scenario_label}</span>
          </p>
        </header>
        <div className="lp-teaser__body">
          {rows.length >= 2 && (
            <div className="lp-teaser__chart">
              {near ? (
                <Suspense fallback={<div className="lp-chart-wait" aria-hidden="true" />}>
                  <TeaserChart result={teaser.result} title={teaser.scenario_label} />
                </Suspense>
              ) : (
                <div className="lp-chart-wait" aria-hidden="true" />
              )}
            </div>
          )}
          {facts.length > 0 && (
            <dl className="lp-teaser__facts">
              {facts.map((f) => (
                <div key={f.name}>
                  <dt>{f.label_uz}</dt>
                  <dd>
                    <span className="lp-num">{formatNumber(f.value as number, Math.abs(f.value as number) < 100 ? 2 : 0)}</span>
                    {f.unit ? (f.unit === '%' ? '%' : ` ${f.unit}`) : ''}
                    <span className="lp-sim-tag">Simulyatsiya</span>
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </div>
        {teaser.calibration_targets.length > 0 && (
          <div className="lp-teaser__targets">
            <p>Kalibrlash maqsadlari (kuzatilgan qatorlar):</p>
            <ul>
              {teaser.calibration_targets.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  )
}
