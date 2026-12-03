import { describe, expect, it } from 'vitest'
import { ApiProblem } from '../../api/client'
import { DATASETS, decision, lineage, unitsResult } from './fixtures.test-helpers'
import {
  chartDecisions,
  classAllowed,
  markerNote,
  noProfileReason,
  openingType,
  datasetsForMode,
  decisionEvidence,
  factValue,
  offeredPriceTypes,
  chooseMode,
  parameterIntervals,
  profileFor,
  seriesSource,
  tableRecords,
} from './model'

describe('datasetsForMode', () => {
  it('lists seller-level observed datasets, and the synthetic sample only in evaluation mode', () => {
    expect(datasetsForMode(DATASETS, false).map((d) => d.dataset_id)).toEqual(['retail_shelf'])
    expect(datasetsForMode(DATASETS, true).map((d) => d.dataset_id)).toEqual(['uzex_registry_sample'])
  })
})

describe('classAllowed', () => {
  it('keeps each mode to its own class: observed outside evaluation, the sample in it, simulations and estimates never', () => {
    expect(classAllowed('observed_authorized', false) && classAllowed('aggregated_observations', false)).toBe(true)
    expect(classAllowed('observed_authorized', true)).toBe(false) // never beside the sample
    expect(classAllowed('synthetic_evaluation', false)).toBe(false)
    expect(classAllowed('synthetic_evaluation', true)).toBe(true)
    for (const mode of [false, true]) {
      expect(classAllowed('simulation_output', mode) || classAllowed('estimated_parameters', mode)).toBe(false)
    }
  })
})

describe('tableRecords and factValue', () => {
  it('keys rows by column name and reads facts', () => {
    const units = tableRecords(unitsResult(), 'units')
    expect(units[0]).toMatchObject({ entity_id: 'E1', owner_id: 'OWN-A', posted: true, observations: 120 })
    expect(units[1].district).toBeNull()
    expect(tableRecords(unitsResult(), 'missing')).toEqual([])
    expect(tableRecords(undefined, 'units')).toEqual([])
    expect(factValue(unitsResult(), 'aggregates_left_out')).toBe(1)
    expect(factValue(unitsResult(), 'nope')).toBeNull()
  })
})

describe('offeredPriceTypes', () => {
  it('reads the known types of a 422 price_type_required, and nothing else', () => {
    const problem = (code: string, known?: string) =>
      new ApiProblem({ type: 'about:blank', title: 'x', status: 422, code, detail: 'x', known } as never)
    expect(offeredPriceTypes(problem('price_type_required', 'range_max, range_min'))).toEqual(['range_max', 'range_min'])
    expect(offeredPriceTypes(problem('unknown_product_key', 'a, b'))).toEqual([])
    expect(offeredPriceTypes(new Error('x'))).toEqual([])
    // POST /price-explanations names them price_types (engine.py), the history and local markets known.
    const explain = new ApiProblem({ type: 'about:blank', title: 'x', status: 422, code: 'price_type_required', detail: 'x', price_types: 'executed, initial_offered' } as never)
    expect(offeredPriceTypes(explain)).toEqual(['executed', 'initial_offered'])
  })
})

describe('profileFor', () => {
  it('matches product and price type exactly', () => {
    const profiles = [
      { product_key: 'sugar', price_type: 'retail_avg' },
      { product_key: 'sugar', price_type: 'retail_shelf' },
    ] as never[]
    expect(profileFor(profiles, 'sugar', 'retail_shelf')).toBe(profiles[1])
    expect(profileFor(profiles, 'oil', 'retail_shelf')).toBeUndefined()
    expect(profileFor(undefined, 'sugar', null)).toBeUndefined()
  })
})

describe('decisionEvidence', () => {
  const format = { price: (v: number) => String(v), percent: (v: number) => `${v}%` }

  it('marks the previous period’s rows as before and the decision period’s as end, with the formula', () => {
    const d = decision()
    const ev = decisionEvidence(d, d.rows.map((r) => lineage(r.observation_id)), 'market_dna/1.1.0', format)
    expect(ev.rows.map((r) => [r.date, r.role])).toEqual([
      ['2025-03-31', 'before'],
      ['2025-04-01', 'end'],
    ])
    expect(ev.formula).toBe('Δ = 100 × (10800 / 10000 − 1) = 8%')
    expect(ev.method).toEqual({ id: 'market_dna.decision_history', version: 'market_dna/1.1.0' })
    expect(ev.shown).toEqual({ value: 8, precision: 2, text: '8%' })
    expect(ev.limitations).toEqual([])
    expect(ev.sources).toHaveLength(1)
  })

  it('states that a period price is the median of several rows', () => {
    const d = decision({ rows: [...decision().rows, { ...decision().rows[1], observation_id: 'E1:2025-04-01b' }] })
    const ev = decisionEvidence(d, [], 'v', format)
    expect(ev.limitations[0]).toMatch(/medianasi/)
  })
})

describe('parameterIntervals', () => {
  const param = (over: object) =>
    ({ parameter_id: 'p', component: 'pass_through', label_uz: 'P', value: 0.5, unit: 'elastiklik', status: 'estimated', note_uz: null, uncertainty: { ci_low: 0.3, ci_high: 0.7 }, ...over }) as never
  it('keeps one unit per chart, falls back to the estimate without an interval, and lists unidentified parameters as gaps', () => {
    const { rows, gaps } = parameterIntervals(
      [
        param({ parameter_id: 'a' }),
        param({ parameter_id: 'b', uncertainty: null, value: -0.2 }),
        param({ parameter_id: 'c', value: null, status: 'not_identifiable', note_uz: 'omil o‘zgarmagan' }),
        param({ parameter_id: 'd', unit: '%' }),
      ],
      'elastiklik',
    )
    expect(rows.map((r) => [r.id, r.low, r.value, r.high])).toEqual([
      ['a', 0.3, 0.5, 0.7],
      ['b', -0.2, -0.2, -0.2],
    ])
    expect(gaps).toEqual([{ id: 'c', label: 'P', note: 'omil o‘zgarmagan' }])
  })
})

describe('chooseMode', () => {
  const d = (id: string, demo = false) => ({ id, demo })
  it('shows the organizer sample in evaluation and when nothing is observed, never the generated demo datasets', () => {
    const sample = [d('organizer'), d('demo_retail', true)]
    expect(chooseMode([], sample, false)).toEqual({ datasets: [d('organizer')], synthetic: true, demo: true })
    expect(chooseMode([d('real')], sample, true).datasets.map((x) => x.id)).toEqual(['organizer'])
    expect(chooseMode([d('real')], sample, false)).toEqual({ datasets: [d('real')], synthetic: false, demo: false })
    expect(chooseMode([], [d('demo_retail', true)], false)).toEqual({ datasets: [], synthetic: false, demo: false }) // demo alone: nothing
  })

  it('names the source of a unit’s series: the organizer sample by name, demo data and observed datasets by label', () => {
    expect(seriesSource('synthetic_evaluation', false, 'Tashkilotchi namunasi')).toBe('tashkilotchi namunasi (sintetik)')
    expect(seriesSource('synthetic_evaluation', true, 'Namuna chakana')).toBe('Namuna chakana (sintetik)')
    expect(seriesSource('observed_public', false, 'uzex.uz narx darajalari')).toBe('uzex.uz narx darajalari')
  })

  it('marks every decision up to 40, otherwise the 12 largest moves in date order, and says so', () => {
    const day = (i: number) => `2025-${String(1 + Math.floor(i / 28)).padStart(2, '0')}-${String(1 + (i % 28)).padStart(2, '0')}`
    const forty = Array.from({ length: 40 }, (_, i) => decision({ obs_date: day(i), change_pct: i % 2 ? 1 : -1 }))
    expect(chartDecisions(forty)).toHaveLength(40)
    expect(markerNote(40)).toBe('')
    // 41 decisions: moves of ±(i+1) %, the 12 largest are the last 12 (30…41 %), signs alternating.
    const many = Array.from({ length: 41 }, (_, i) => decision({ obs_date: day(i), change_pct: (i % 2 ? -1 : 1) * (i + 1) }))
    const shown = chartDecisions(many)
    expect(shown.map((d) => Math.abs(d.change_pct))).toEqual([30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41])
    expect(shown.map((d) => d.obs_date)).toEqual([...shown.map((d) => d.obs_date)].sort())
    expect(markerNote(41)).toBe(' · eng katta 12 tasi belgilangan; hammasi jadvalda')
  })

  it('opens a unit on the dataset’s primary type, else the dataset’s first type the unit has, never two at once', () => {
    const uzex = [{ price_type: 'range', primary: true }, { price_type: 'range_min' }, { price_type: 'range_max' }]
    expect(openingType(['range_max', 'range_min'], uzex)).toBe('range_min') // the pair's primary is no unit's type
    expect(openingType(['executed', 'initial_offered'], [{ price_type: 'executed', primary: true }, { price_type: 'initial_offered' }])).toBe('executed')
    expect(openingType(['other'], uzex)).toBe('other')
    expect(openingType([], uzex)).toBeNull()
  })

  it('says why a named dataset gives no Market DNA profile, by its cause', () => {
    const seller = { label: 'uzex.uz narx darajalari', entity_level: 'seller' as const, demo: false }
    expect(noProfileReason(undefined, 'nope')).toBe('«nope» joriy snapshotda yo‘q.')
    expect(noProfileReason({ ...seller, label: 'uzex.uz haftalik kotirovkalari', entity_level: 'product' }, 'q', 'Shakar')).toBe(
      '«Shakar»: «uzex.uz haftalik kotirovkalari» mahsulot darajasida: sotuvchi narx qatori yo‘q, korxona profili tuzilmaydi.',
    )
    expect(noProfileReason({ ...seller, demo: true }, 'demo_retail')).toBe('Sintetik demo maʼlumotlar faqat simulyatsiya va baholashda ishlatiladi.')
    expect(noProfileReason(seller, 'uzex_monitoring')).toBe('«uzex.uz narx darajalari» joriy rejimda ko‘rsatilmaydi.')
  })
})
