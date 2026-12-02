import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { Icon } from '../../design-system/icons/Icon'
import { landing } from '../../content'
import { formatDate, formatMoney, formatNumber, formatPercent } from '../../lib/format'
import { RevealLines } from './motion'
import { useInViewOnce } from './useInViewOnce'
import { columnUnit, comparisonOf, factValue, hostOf, storySteps, type Comparison, type PublicHighlight, type StoryStep } from './publicData'

// ECharts loads only when the story comes near the viewport.
const StoryChart = lazy(() => import('./StoryChart'))

/**
 * The one scroll-driven chart story (directive 02 §2): the published daily price range of the uzex.uz series, with
 * the chart held in place while its beats scroll past it. Each beat is a day of the series: the first day, the
 * series' own comparison days (chosen by the API: the same sellers at both ends) and the last day of the period.
 * The API serves the series only inside the source's open window; a stale one is labelled as history with its date.
 */
export function PriceStory({ item }: { item: PublicHighlight }) {
  const compare = useMemo(() => comparisonOf(item), [item])
  const steps = useMemo(() => storySteps(item.result, compare), [item.result, compare])
  const [active, setActive] = useState(0)
  const [sectionRef, near] = useInViewOnce<HTMLElement>('800px 0px')
  const stepRefs = useRef<(HTMLLIElement | null)[]>([])

  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') return
    // A beat becomes active when it crosses the middle of the viewport.
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) setActive(Number((e.target as HTMLElement).dataset.step))
        }
      },
      { rootMargin: '-48% 0px -48% 0px' },
    )
    stepRefs.current.forEach((el) => el && io.observe(el))
    return () => io.disconnect()
  }, [steps.length])

  if (steps.length < 2) return null
  const unit = columnUnit(item.result, 'value_min') ?? ''
  const product = item.title_uz.split(':')[0]
  const periods = factValue(item.result, 'periods')
  const withData = factValue(item.result, 'periods_with_data')
  const observations = factValue(item.result, 'observations')

  return (
    <section ref={sectionRef} id="tarix" className="lp-section lp-story" aria-labelledby="story-title">
      <header className="lp-section__head">
        <p className="eyebrow">{landing.story.eyebrow}</p>
        <RevealLines id="story-title" className="lp-h2" lines={[landing.story.title]} />
        <p className="lp-lede">{landing.story.lede}</p>
        <p className="lp-meta">
          <span className="lp-chip lp-chip--observed">
            <Icon name="eye" size={12} />
            {item.data_class_label}
          </span>
          {item.stale && (
            <span className="lp-chip lp-chip--stale">
              <Icon name="history" size={12} />
              Tarixiy ma’lumot · holati: {formatDate(item.as_of ?? item.period_end)}
            </span>
          )}
          <span>{product}</span>
          <span>
            {formatDate(item.period_start)} – {formatDate(item.period_end)}
          </span>
          {typeof periods === 'number' && typeof withData === 'number' && (
            <span>
              {formatNumber(periods)} kundan {formatNumber(withData)} kunida kuzatuv
              {typeof observations === 'number' ? ` · ${formatNumber(observations)} kuzatuv` : ''}
            </span>
          )}
          <span>
            Manba:{' '}
            <a href={item.source_url} target="_blank" rel="noreferrer noopener">
              {hostOf(item.source_url)}
            </a>
          </span>
        </p>
      </header>

      <div className="lp-story__body">
        <div className="lp-story__chart">
          <div className="lp-story__frame">
            {near ? (
              <Suspense fallback={<div className="lp-chart-wait" aria-hidden="true" />}>
                <StoryChart result={item.result} steps={steps} compare={compare} active={active} title={product} />
              </Suspense>
            ) : (
              <div className="lp-chart-wait" aria-hidden="true" />
            )}
          </div>
        </div>
        <ol className="lp-story__steps">
          {steps.map((step, i) => (
            <li
              key={step.kind}
              ref={(el) => {
                stepRefs.current[i] = el
              }}
              data-step={i}
              data-active={i === active || undefined}
              className="lp-step"
            >
              <p className="lp-step__date">{formatDate(step.period)}</p>
              <h3 className="lp-step__title">{stepTitle(step, compare)}</h3>
              <p className="lp-step__body">{stepBody(step, unit, compare)}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

function stepTitle(step: StoryStep, compare: Comparison | null): string {
  if (step.kind === 'start') return 'Kuzatuv boshlanishi'
  if (step.kind === 'compare_start') return `Taqqoslash boshlanishi: bir xil ${formatNumber(compare?.sellers ?? step.sellers)} sotuvchi`
  if (step.kind === 'compare_end') return `Bir xil ${formatNumber(compare?.sellers ?? step.sellers)} sotuvchi kuzatilgan oxirgi kun`
  return 'Davrning oxirgi kuni'
}

function stepBody(step: StoryStep, unit: string, compare: Comparison | null): string {
  const range = `Kunlik narx: minimal ${formatMoney(step.min, unit)}, maksimal ${formatMoney(step.max, unit)}.`
  const sellers = `${formatNumber(step.sellers)} sotuvchi kuzatilgan.`
  if (step.kind === 'start') {
    const opens = compare?.start === step.period ? ' Taqqoslash shu kundan boshlanadi.' : ''
    return `${range} ${sellers}${opens}`
  }
  if (step.kind === 'compare_start') return `${range} ${sellers}`
  if (step.kind === 'compare_end') {
    const delta = compare?.changePct != null ? ` Taqqoslash boshiga nisbatan minimal narx ${formatPercent(compare.changePct, 2)}.` : ''
    return `${range}${delta}`
  }
  const outside = compare ? ' Sotuvchilar tarkibi boshqacha, shuning uchun bu kun taqqoslamaga kirmaydi.' : ''
  return `${range} ${sellers}${outside}`
}
