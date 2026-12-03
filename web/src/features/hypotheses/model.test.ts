import { describe, expect, it } from 'vitest'
import { CASE, explanation, MATRIX, oe, ROWS, row } from './fixtures.test-helpers'
import { isMarketId } from './marketId'
import { matrixRows } from './blocks/adapters'
import { ApiProblem } from '../../api/client'
import { assessmentCounts, decompositionOf, EVENT_TYPE_UZ, eventMarkers, eventSourceOf, filterRows, calendarLabel, ENTRY_STATUS_UZ, methodLabel, methodologyVersion, modelLabel, modelRefLabel, movementOf, priceTypeChoices, scopeEventOf, stateTally, supportedTogether } from './model'
import { assessmentOf, EVALUATION_STATUS } from './status'

describe('observed against expected', () => {
  it('compares the API’s observed change with its expected interval over the same window', () => {
    expect(movementOf(oe(true))).toEqual({ observed_pct: 12, expected_pct: 2, low_pct: -1, high_pct: 5, level: 0.95, residual_pct: 9.8 })
  })

  it('has nothing to compare without a fitted model', () => {
    expect(movementOf(oe(false))).toBeNull()
  })

  it('reads the API’s event markers', () => {
    expect(eventMarkers(oe(true))).toEqual([{ date: '2026-11-03', kind: 'start', label: 'Boshlanish' }])
  })
})

describe('decomposition', () => {
  it('is drawn only when the engine marks it valid', () => {
    expect(decompositionOf(explanation(false))).toBeNull()
  })

  it('uses additive log points that sum with the residual to the observed change', () => {
    const d = decompositionOf(explanation(true))
    expect(d).not.toBeNull()
    expect(d?.contributions).toEqual([{ factor: 'wholesale_price', label: 'Ulgurji narx', log_points: expect.closeTo(1.98, 10), pct: 2 }])
    // 100 × ln(1.12) and 100 × ln(1.098): exact unit conversions of the API's percents.
    expect(d?.total_log_points).toBeCloseTo(11.333, 3)
    expect(d?.unexplained_log_points).toBeCloseTo(9.349, 3)
  })

  it('leaves out factors the engine did not evaluate', () => {
    const ex = explanation(true)
    ex.factors = [{ ...ex.factors[0], evidence_state: 'not_evaluated' }]
    expect(decompositionOf(ex)).toBeNull()
  })
})

describe('matrix filters', () => {
  const VIEWS = matrixRows(ROWS)

  it('filters by assessment, by unresolved and by evidence availability', () => {
    expect(filterRows(VIEWS, 'SUPPORTING_EVIDENCE', 'all').map((r) => r.id)).toEqual(['H01', 'H02'])
    expect(filterRows(VIEWS, 'unresolved', 'all').map((r) => r.id)).toEqual(['H03', 'H11'])
    expect(filterRows(VIEWS, 'no_assessment', 'all').map((r) => r.id)).toEqual(['H03', 'H14'])
    expect(filterRows(VIEWS, 'all', 'missing').map((r) => r.id)).toEqual(['H03'])
    expect(filterRows(VIEWS, 'all', 'complete')).toHaveLength(4)
  })

  it('counts assessments only among evaluated hypotheses', () => {
    expect(assessmentCounts(VIEWS)).toEqual({ all: 5, unresolved: 2, no_assessment: 2, SUPPORTING_EVIDENCE: 2, INCONCLUSIVE: 1 })
  })

  it('names every supported hypothesis instead of picking one', () => {
    expect(supportedTogether(matrixRows(MATRIX.rows))).toEqual(['H01', 'H02'])
    expect(supportedTogether(matrixRows([row({ evidence_assessment: 'MIXED_EVIDENCE' })]))).toEqual([])
  })
})

describe('case scope as an event', () => {
  const scoped = { ...CASE, signals: [], dataset_id: 'narxstat_weekly', product_key: 'shakar', period_start: '2026-11-16', period_end: '2026-11-23' }

  it('turns a district scope into an analyst interval on the district series', () => {
    expect(scopeEventOf({ ...scoped, data_classes: ['aggregated_observations'], entity_ids: ['narxstat:1726290'] })).toEqual({
      origin: 'analyst_interval',
      dataset_id: 'narxstat_weekly',
      product_key: 'shakar',
      observation_start: '2026-11-16',
      observation_end: '2026-11-23',
      entity_ids: ['narxstat:1726290'],
      market_id: null,
      mode: 'observed',
    })
  })

  it('passes a well-formed market id from the case, never a malformed one', () => {
    const district = { ...scoped, data_classes: ['aggregated_observations'], entity_ids: ['narxstat:1726290'] }
    expect(scopeEventOf({ ...district, market_id: 'district:toshkent_shahri:1726290' })?.market_id).toBe('district:toshkent_shahri:1726290')
    expect(scopeEventOf({ ...district, market_id: 'toshkent-shahri.yashnobod' })?.market_id).toBeNull()
  })

  it('keeps a synthetic case in evaluation mode, and needs a series and a period', () => {
    expect(scopeEventOf({ ...scoped, data_classes: ['synthetic_evaluation'] })?.mode).toBe('synthetic_evaluation')
    expect(scopeEventOf({ ...scoped, data_classes: ['simulation_output'] })).toBeNull()
    expect(scopeEventOf({ ...scoped, period_end: null })).toBeNull()
    expect(scopeEventOf(CASE)).toBeNull()
  })

  it('accepts only the pinned market ids', () => {
    expect(['district:toshkent_shahri:1726290', 'region:toshkent_shahri:1726', 'exchange:uzex'].every(isMarketId)).toBe(true)
    expect(['toshkent-shahri.yashnobod', 'district:toshkent_shahri:yashnobod', 'market:x'].some(isMarketId)).toBe(false)
  })
})

describe('case signals as events', () => {
  it('sends the signal; the server records the producing engine', () => {
    expect(eventSourceOf({ signal_id: 's', engine: 'surveillance' } as never)).toEqual({ origin: 'signal', signal_id: 's' })
  })
})

describe('hypotheses summary for the case page', () => {
  it('tallies rows by what they show: the assessment when evaluated, otherwise the evaluation status', () => {
    const tally = stateTally(ROWS)
    expect(tally.map((t) => [t.p.label, t.ids])).toEqual(
      ROWS.reduce<[string, string[]][]>((acc, r) => {
        const label = r.evaluation_status === 'EVALUATED' ? assessmentOf(r.evaluation_status, r.evidence_assessment).label : EVALUATION_STATUS[r.evaluation_status].label
        const hit = acc.find(([l]) => l === label)
        if (hit) hit[1].push(r.hypothesis_id)
        else acc.push([label, [r.hypothesis_id]])
        return acc
      }, []),
    )
    expect(tally.reduce((n, t) => n + t.ids.length, 0)).toBe(ROWS.length)
  })
})

describe('price type choice for an interval event', () => {
  const problem = (extra: Record<string, unknown>) =>
    new ApiProblem({ title: 'Unprocessable', status: 422, detail: 'Qatorda bir nechta narx turi bor', code: 'price_type_required', ...extra })

  it('lists the server’s price types once each, trimmed, in its order', () => {
    expect(priceTypeChoices(problem({ price_types: 'executed, initial_offered,executed , ' }))).toEqual(['executed', 'initial_offered'])
  })

  it('offers nothing for any other problem, a missing list or a non-problem error', () => {
    expect(priceTypeChoices(problem({ code: 'unknown_product_key', price_types: 'executed' }))).toEqual([])
    expect(priceTypeChoices(problem({}))).toEqual([])
    expect(priceTypeChoices(problem({ price_types: ['executed'] }))).toEqual([])
    expect(priceTypeChoices(new Error('price_type_required'))).toEqual([])
    expect(priceTypeChoices(null)).toEqual([])
  })
})

describe('event type names', () => {
  it('names a persistent rise as surveillance’s signals and screens do («Barqaror narx o‘sishi»)', () => {
    expect(EVENT_TYPE_UZ.persistent_price_increase).toBe('Barqaror narx o‘sishi')
    expect(Object.values(EVENT_TYPE_UZ).filter((label) => label.startsWith('Davomli'))).toEqual([])
  })
})

describe('method and model names', () => {
  it('names the engine’s method_ids in Uzbek (xray-hypotheses’ names), and an unknown one plainly, never by its id', () => {
    expect(methodLabel('integrity.lineage_checks@1.0.0')).toBe('Ma’lumot yaxlitligi va kelib chiqishi tekshiruvi')
    expect(methodLabel('explanation.explain@price_explanation/1.1.0')).toBe('Narx izohi modeli')
    expect(methodLabel('supply.co_movement')).toBe('Taklif hajmi va narxning birgalikdagi harakati')
    expect(methodLabel('analyst.record@1')).toBe('Tahlilchi yozuvi')
    expect(methodLabel('future.method@2.0.0')).toBe('Tahliliy usul')
  })

  it('names a model and a methodology by their version number only', () => {
    expect(modelLabel('price_explanation/1.1.0')).toBe('Narx izohi modeli 1.1.0')
    expect(modelLabel('market_dna/1.1.0')).toBe('Bozor DNKsi modeli 1.1.0')
    expect(modelLabel('other_model')).toBe('Model')
    expect(methodologyVersion('hypotheses/1.0.0')).toBe('1.0.0')
  })
})

describe('reference names (directive 14 §15)', () => {
  it('names a model reference, a registry status and a calendar in words', () => {
    expect(modelRefLabel('price_explanation', 'price_explanation/1.1.0')).toBe('Narx izohi modeli 1.1.0')
    expect(modelRefLabel('lag_model', '2.0.0')).toBe('Kechikish modeli 2.0.0')
    expect(modelRefLabel('rule', null)).toBe('Qoida')
    expect(ENTRY_STATUS_UZ.verified_from_source).toBe('manbadan tasdiqlangan')
    expect(calendarLabel('observed_activity')).toBe('savdo kalendari, kuzatilgan savdo kunlari')
    expect(calendarLabel('trading_calendar:uzex_registry_sample:observed')).toBe('savdo kalendari, kuzatilgan savdo kunlari')
    expect(calendarLabel('official_schedule')).toBe('savdo kalendari, rasmiy savdo jadvali')
    expect(calendarLabel('something_else')).toBe('savdo kalendari')
  })
})
