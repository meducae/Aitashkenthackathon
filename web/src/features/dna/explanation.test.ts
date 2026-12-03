import { describe, expect, it } from 'vitest'
import {
  DEFAULT_DRIVERS,
  benchmarkView,
  comparisonRows,
  diagnosticRows,
  draftFromParams,
  draftProblem,
  explainHref,
  explanationDatasets,
  explanationMode,
  factorRows,
  logToPct,
  missingEvidence,
  modelCheck,
  RECONCILE_TOL,
  reconciliation,
  requestBody,
  sourceText,
} from './explanation'
import { DATASETS, explanationRun } from './fixtures.test-helpers'

describe('draftFromParams', () => {
  it('reads the request from the URL with the server default drivers', () => {
    const draft = draftFromParams(
      new URLSearchParams('dataset=retail_shelf&product=sugar&entity=E1&price_type=retail_shelf&start=2025-04-01&end=2025-04-07'),
    )
    expect(draft).toEqual({
      dataset_id: 'retail_shelf',
      product_key: 'sugar',
      entity_id: 'E1',
      price_type: 'retail_shelf',
      event_start: '2025-04-01',
      event_end: '2025-04-07',
      drivers: [...DEFAULT_DRIVERS],
    })
    expect(requestBody(draft)).toMatchObject({ entity_id: 'E1', drivers: DEFAULT_DRIVERS })
  })

  it('drops unknown drivers and malformed dates instead of guessing, and keeps an empty driver choice', () => {
    const draft = draftFromParams(new URLSearchParams('start=1.4.2025&end=2025-04-07&drivers=usd_uzs,cartel'))
    expect(draft.event_start).toBeNull()
    expect(draft.drivers).toEqual(['usd_uzs'])
    expect(draftFromParams(new URLSearchParams('drivers=,')).drivers).toEqual([])
    expect(draftFromParams(new URLSearchParams('start=2025-02-31&end=2025-13-01'))).toMatchObject({ event_start: null, event_end: null })
    expect(draft.entity_id).toBeNull() // no unit: the market median
  })
})

describe('draftProblem', () => {
  const base = draftFromParams(new URLSearchParams('dataset=d&product=p&start=2025-04-01&end=2025-04-07'))
  it('names what is missing or inconsistent', () => {
    expect(draftProblem(base)).toBeNull()
    expect(draftProblem({ ...base, event_end: null })).toMatch(/oxirini/)
    expect(draftProblem({ ...base, event_start: '2025-04-08' })).toMatch(/oxiridan keyin/)
    expect(draftProblem({ ...base, product_key: null })).toMatch(/mahsulot/)
  })
})

describe('explanationDatasets', () => {
  it('offers observed classes, the sample only in evaluation mode, never simulations', () => {
    const all = [...DATASETS, { ...DATASETS[0], dataset_id: 'sim', data_class: 'simulation_output' as const }]
    expect(explanationDatasets(all, false).map((d) => d.dataset_id)).toEqual(['retail_shelf', 'siat_retail'])
    expect(explanationDatasets(all, true).map((d) => d.dataset_id)).toEqual(['uzex_registry_sample'])
  })
})

describe('explanationMode', () => {
  it('stands the labelled sample in only when the snapshot has no observed dataset, decided by the snapshot', () => {
    expect(explanationMode(DATASETS, false)).toMatchObject({ synthetic: false, demo: false })
    const sampleOnly = [DATASETS[2]]
    expect(explanationMode(sampleOnly, false)).toMatchObject({ synthetic: true, demo: true })
    expect(explanationMode(sampleOnly, true)).toMatchObject({ synthetic: true, demo: true }) // a demo stays one after eval=1
    expect(explanationMode(sampleOnly, false).datasets.map((d) => d.dataset_id)).toEqual(['uzex_registry_sample'])
  })
})

describe('run figures', () => {
  it('converts log intervals to percent and keeps the server labels and reasons', () => {
    expect(logToPct(Math.log(1.08))).toBeCloseTo(8, 10)
    expect(logToPct(null)).toBeNull()
    const [trend, fx, wholesale] = factorRows(explanationRun())
    expect(trend).toMatchObject({ label: 'Hodisagacha o‘rtacha o‘zgarish (drift)', factorClass: 'Ichki omil', minorShare: 0.013 })
    expect(fx.lowPct).toBeCloseTo(100 * Math.expm1(0.003), 10)
    expect(fx.highPct).toBeCloseTo(100 * Math.expm1(0.0186), 10)
    expect(fx.stateLabel).toBe('Mavjud ma’lumot tasdiqlaydi')
    expect(wholesale).toMatchObject({ state: 'not_evaluated', contributionPct: null, lowPct: null })
    expect(wholesale.reason).toMatch(/ulgurji/)
  })

  it('lists the missing evidence: sources not connected, then factors the run could not evaluate', () => {
    expect(missingEvidence(explanationRun()).map((m) => m.factor)).toEqual(['procurement_costs', 'wholesale_price'])
  })

  it('reads the chronological check against the drift-only forecast', () => {
    expect(modelCheck(explanationRun())).toEqual({ kind: 'beats', skill: 0.18 })
    const worse = explanationRun({ diagnostics: { oos_skill: -0.05 } })
    expect(modelCheck(worse)).toEqual({ kind: 'no_better', skill: -0.05 })
    expect(modelCheck(explanationRun({ diagnostics: { reason: 'kam' } }))).toEqual({ kind: 'not_evaluated', reason: 'kam' })
    expect(modelCheck(explanationRun({ diagnostics: {} }))).toEqual({ kind: 'not_evaluated', reason: null })
    expect(modelCheck(explanationRun({ diagnostics: { oos_skill: 0.004 } })).kind).toBe('no_better') // not "0 % better"
  })

  it('labels the diagnostics the run carries, in a fixed order', () => {
    const keys = diagnosticRows(explanationRun()).map((r) => r.key)
    expect(keys.slice(0, 3)).toEqual(['freq', 'base_period', 'end_period'])
    expect(keys).not.toContain('oos_skill') // shown as the model check, not as a raw row
    expect(keys).not.toContain('residual_z') // not in this run
  })

  it('checks that the displayed contributions and residual reproduce the observed change', () => {
    expect(reconciliation(explanationRun())?.ok).toBe(true) // the fixture adds up
    // The stored sugar run 01a23b39 as displayed: trend, USD/UZS, seasonality; observed −9.420666 %, residual −5.768301 %.
    const base = explanationRun().factors[0]
    const factor = (f: string, v: number) => ({ ...base, factor: f, contribution_log: v })
    const sugar = explanationRun({
      observed_change_pct: -9.420666,
      residual_change_pct: -5.768301,
      factors: [factor('trend', -0.00157462), factor('usd_uzs', -0.00512106), factor('seasonality', -0.03283487)],
    })
    expect(Math.abs(reconciliation(sugar)!.diff)).toBeLessThanOrEqual(RECONCILE_TOL)
    const broken = explanationRun({ ...sugar, factors: sugar.factors.slice(1) }) // one contribution missing
    expect(reconciliation(broken)?.ok).toBe(false)
    expect(reconciliation(explanationRun({ decomposition_valid: false }))).toBeNull()
  })

  it('states missing sources in Uzbek, also for runs stored with the old table names', () => {
    const run = explanationRun({
      unavailable_variables: [{ factor: 'promotions', label_uz: 'Aksiya va chegirmalar', missing_source: 'obs.price_observations.promo: hodisa davrida aksiya belgisi kuzatilmagan (manba bermaydi)' }],
      factors: [
        {
          factor: 'supply_change',
          factor_class: 'competition',
          evidence_state: 'not_evaluated',
          contribution_log: null,
          contribution_pct: null,
          interval: null,
          details: { label_uz: 'Taklif hajmining o‘zgarishi', reason: 'obs.supply_observations: bu qator uchun taklif hajmi kuzatilmagan' },
        },
      ],
    })
    const needs = missingEvidence(run).map((m) => m.need)
    expect(needs).toEqual(['Narx kuzatuvlaridagi aksiya belgisi: hodisa davrida kuzatilmagan (manba bermaydi)', 'Taklif hajmi kuzatuvlari: bu qator uchun kuzatilmagan'])
    expect(needs.join(' ')).not.toMatch(/obs\./)
    expect(sourceText('boshqa sabab')).toBe('boshqa sabab')
  })

  it('reads the diagnostics in Uzbek: frequency, dates, stability, model terms, a tiny p-value as a bound', () => {
    const run = explanationRun({
      diagnostics: {
        freq: 'month',
        base_period: '2026-06-01',
        end_period: '2026-10-01',
        stability: 'stable',
        drivers_in_model: 'trend, usd_uzs',
        ljung_box_p: 2.166e-5,
        training_rows: 30,
        transformation: 'Δlog',
      },
    })
    const value = Object.fromEntries(diagnosticRows(run).map((r) => [r.key, r.value]))
    expect(value).toMatchObject({
      freq: 'oylik',
      base_period: '01.06.2026',
      end_period: '01.10.2026',
      stability: 'barqaror',
      drivers_in_model: 'trend (drift), USD/UZS rasmiy kursi',
      ljung_box_p: '< 0,0001',
      training_rows: 30,
      transformation: 'Δlog',
    })
    expect(diagnosticRows(explanationRun({ diagnostics: { stability: 'new_state', ljung_box_p: 0.02 } })).map((r) => r.value)).toEqual([
      0.02,
      'new_state',
    ])
  })

  it('reads the model comparison relative to the driver model, with a one-SE verdict', () => {
    const rows = comparisonRows(explanationRun())
    expect(rows.map((r) => [r.model, r.verdict])).toEqual([
      ['drivers', 'base'],
      ['drift', 'drivers_better'], // 8.2e-6 > its SE 2.1e-6
      ['zero_change', 'within'], // 0.8e-6 within its SE 1.9e-6
      ['seasonal_naive', 'not_scored'],
    ])
    expect(rows[1].relativePct).toBeCloseTo(100 * (0.005 / 0.0041 - 1), 10)
    expect(rows[3].relativePct).toBeNull()
    expect(comparisonRows(explanationRun({ model_comparison: undefined }))).toEqual([])
  })

  it('reads the benchmark membership', () => {
    const b = benchmarkView(explanationRun())
    expect(b.members).toEqual([{ unit: 'OWN-B', entities: 'Do‘kon 3' }])
    expect(b.excluded[0]).toEqual({ entity: 'Do‘kon 1', reason: 'izohlanayotgan birlik' })
    expect(b.minMembers).toBe(2)
  })
})

describe('explainHref', () => {
  it('prefills the request for one decision, in the same mode', () => {
    const href = explainHref({
      dataset_id: 'uzex_registry_sample',
      product_key: 'sugar',
      entity_id: 'S-01',
      price_type: 'initial_offered',
      start: '2024-06-03',
      end: '2024-06-03',
      synthetic: true,
    })
    expect(href).toBe(
      '/narx-izohi?dataset=uzex_registry_sample&product=sugar&start=2024-06-03&end=2024-06-03&entity=S-01&price_type=initial_offered&eval=1',
    )
  })
})
