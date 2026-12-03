// @vitest-environment jsdom
import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import {
  actionProps,
  EvidenceInspectorBlock,
  FactorWaterfallBlock,
  HypothesisMatrixBlock,
  inspectorProps,
  InvestigationActionBlock,
  flowSteps,
  fromExplanation,
  counterfactualProps,
  matrixProps,
  NotesBlock,
  notesFromEvaluation,
  ObservedExpectedBlock,
  observedExpectedProps,
  notesFromRecords,
  PERCENT_FROM_BASE,
  runPathsProps,
  SimulationComparisonBlock,
  type ExplanationLike,
  type RunPathsLike,
} from './blocks'
import type { AnalystEvidenceOut, CounterfactualComparison } from '../../api/generated/contracts'
import { Comparison } from './CounterfactualLab'
import { ACTIONS, EVALUATION, explanation, GRAPH, MATRIX, oe, request, row, RUN } from './fixtures.test-helpers'

const priceChart = vi.hoisted(() => ({ props: [] as Record<string, unknown>[] }))
vi.mock('../../charts/PriceChart', () => ({
  PriceChart: (p: { title: string }) => {
    priceChart.props.push(p)
    return <div role="img" aria-label={p.title} />
  },
}))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

describe('shared blocks on plain data', () => {
  it('maps the matrix and draws both status dimensions per row, without a probability', () => {
    render(<HypothesisMatrixBlock {...matrixProps(MATRIX)} onSelect={() => {}} />)
    const table = screen.getByRole('region', { name: 'Gipotezalar jadvali' })
    expect(within(table).getAllByRole('columnheader')).toHaveLength(8)
    expect(table.textContent).not.toMatch(/ehtimol|%/)
    expect(within(table).getAllByRole('button').length).toBe(MATRIX.rows.length)
  })

  it('has a compact density for a narrow host, and no row buttons when nothing listens', () => {
    render(<HypothesisMatrixBlock {...matrixProps(MATRIX)} density="compact" filters={false} />)
    const table = screen.getByRole('region', { name: 'Gipotezalar jadvali' })
    expect(within(table).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Gipoteza', 'Baholash holati · dalil bahosi', 'Qo‘llab-quvvatlovchi', 'Zid', 'Yetishmaydi'])
    expect(within(table).queryAllByRole('button')).toHaveLength(0)
    expect(screen.queryByRole('radiogroup')).toBeNull()
  })

  it('groups evidence by relationship, marks shared evidence as not independent and hands source rows to the host', () => {
    const open = vi.fn()
    render(<EvidenceInspectorBlock evaluation={inspectorProps(EVALUATION, GRAPH)} onOpenSource={open} headingLevel={2} />)
    const group = screen.getByRole('region', { name: 'Qo‘llab-quvvatlovchi dalillar' })
    expect(within(group).getByText('Mustaqil emas')).toBeTruthy()
    // Without onSelectHypothesis the hypotheses it is shared with are plain text, not buttons.
    expect(within(group).queryByRole('button', { name: 'H02' })).toBeNull()
    fireEvent.click(within(group).getByRole('button', { name: /Manba qatorlari/ }))
    expect(open).toHaveBeenCalledWith('test_dataset', ['o1', 'o2'])
    expect(screen.getByRole('heading', { level: 2 })).toBeTruthy()
  })

  it('names methods and models in Uzbek, with raw ids only as tooltips (review: no method ids on /gipotezalar)', () => {
    const ev = {
      ...EVALUATION,
      method_id: 'integrity.lineage_checks',
      method_version: '1.0.0',
      methodology_version: 'hypotheses/1.0.0',
      tests: EVALUATION.tests.map((t) => ({ ...t, method_id: 'explanation.explain', method_version: 'price_explanation/1.1.0' })),
    }
    const graph = { ...GRAPH, evidence: GRAPH.evidence.map((e) => ({ ...e, method_id: 'explanation.driver_series', method_version: 'price_explanation/1.1.0', model_version: 'price_explanation/1.1.0' })) }
    const { container } = render(<EvidenceInspectorBlock evaluation={inspectorProps(ev, graph)} />)
    expect(screen.getByText('Ma’lumot yaxlitligi va kelib chiqishi tekshiruvi').getAttribute('title')).toBe('integrity.lineage_checks@1.0.0')
    expect(screen.getByText(/metodika 1\.0\.0/)).toBeTruthy()
    expect(screen.getByText('Usul: Narx izohi modeli').getAttribute('title')).toBe('explanation.explain@price_explanation/1.1.0')
    expect(screen.getByText(/usul: Omil qatori/)).toBeTruthy()
    expect(screen.getByText(/Narx izohi modeli 1\.1\.0/)).toBeTruthy()
    expect(container.textContent).not.toMatch(/lineage_checks|price_explanation|driver_series|explanation\.explain|hypotheses\//)
  })

  it('says when an evidence item is not in the run’s graph instead of inventing it', () => {
    render(<EvidenceInspectorBlock evaluation={inspectorProps(EVALUATION, null)} />)
    expect(screen.getByText(/bu ishga tushirishning dalil grafigida topilmadi/)).toBeTruthy()
  })

  it('lists requests in rank order and is read-only without onReview', () => {
    const actions = { ...ACTIONS, evidence_requests: [request({ request_id: 'b', priority_rank: 2 }), request({ request_id: 'a', priority_rank: 1 })] }
    const { rerender } = render(<InvestigationActionBlock {...actionProps(actions)} />)
    const list = screen.getByRole('list', { name: 'Dalil so‘rovlari' })
    expect([...list.children].map((li) => li.firstElementChild?.textContent)).toEqual(['Navbat 1', 'Navbat 2'])
    expect(within(list).queryAllByRole('button', { name: 'So‘ralgan' })).toHaveLength(0)
    const review = vi.fn()
    rerender(<InvestigationActionBlock {...actionProps(actions)} onReview={review} />)
    fireEvent.click(within(list.children[0] as HTMLElement).getAllByRole('button', { name: 'So‘ralgan' })[0])
    expect(review).toHaveBeenCalledWith('a', 'requested')
  })

  it('names a hypothesis’s method in Uzbek, with the method id only as a tooltip', () => {
    render(<HypothesisMatrixBlock {...matrixProps({ ...MATRIX, rows: [row({ hypothesis_id: 'H01', method_id: 'explanation.exchange_rate_pass_through', method_version: '1.0.0' })] })} filters={false} />)
    const table = screen.getByRole('region', { name: 'Gipotezalar jadvali' })
    expect(within(table).getByText('Valyuta kursi uzatilishi (narx izohi modeli)').getAttribute('title')).toBe('explanation.exchange_rate_pass_through@1.0.0')
    expect(table.textContent).not.toMatch(/exchange_rate_pass_through/)
  })

  it('shows no contribution at all when the attribution is not defensible, and says why in the waterfall’s place', () => {
    const note = 'Omillar modeli namunadan tashqari prognozda faqat drift modelidan bir standart xatodan ortiq aniqroq emas.'
    const { rerender } = render(<FactorWaterfallBlock explanation={{ ...explanation(true), attribution_defensible: false, attribution_note_uz: note }} />)
    expect(screen.queryByRole('img')).toBeNull()
    expect(screen.getByText('Omillar bo‘yicha taqsimot ko‘rsatilmaydi')).toBeTruthy()
    expect(screen.getByText(note)).toBeTruthy()
    const table = screen.getByRole('region', { name: 'Omillar taqqoslanishi' })
    // The evidence state per factor stays; its share of the move does not.
    expect(within(table).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Omil', 'Dalil holati'])
    expect(table.textContent).not.toMatch(/%/)
    // A run stored before the comparison has no flag: its valid decomposition is drawn as before.
    rerender(<FactorWaterfallBlock explanation={explanation(true)} />)
    expect(screen.getByRole('img', { name: /omillarga ajratilishi/ })).toBeTruthy()
  })

  it('names the explanation model in Uzbek with its version, the id only as a tooltip', () => {
    render(<FactorWaterfallBlock explanation={{ ...explanation(true), model_version: 'price_explanation/1.1.0' }} />)
    expect(screen.getByText('Narx izohi modeli 1.1.0').getAttribute('title')).toBe('price_explanation/1.1.0')
    expect(screen.queryByText(/price_explanation/)).toBeNull()
  })

  it('keeps the factor table to assessed factors and names each unevaluated one once', () => {
    const base = explanation(true)
    const idle = (factor: string, label: string) => ({
      factor,
      factor_class: 'internal' as const,
      evidence_state: 'not_evaluated' as const,
      contribution_log: null,
      contribution_pct: null,
      interval: null,
      details: { label_uz: label },
    })
    const ex = {
      ...base,
      factors: [...base.factors, idle('inflation', 'Inflyatsiya'), idle('inventory', 'Ombor qoldiqlari')],
      unavailable_variables: [
        { factor: 'inventory', label_uz: 'Ombor qoldiqlari', missing_source: 'manba ulanmagan' },
        // A run stored before F1 names the warehouse table; the page states it in Uzbek (dna's sourceText).
        { factor: 'promo', label_uz: 'Aksiya', missing_source: 'obs.price_observations.promo: hodisa davrida aksiya belgisi kuzatilmagan (manba bermaydi)' },
      ],
    }
    render(<FactorWaterfallBlock explanation={ex} />)
    const table = screen.getByRole('region', { name: 'Omillar taqqoslanishi' })
    expect(within(table).getAllByRole('row')).toHaveLength(2)
    // Unevaluated and not listed as unavailable: named in one line. Unavailable: named once, with its reason.
    expect(screen.getByText('Baholanmagan omillar (1): Inflyatsiya.')).toBeTruthy()
    expect(screen.getAllByText(/Ombor qoldiqlari/)).toHaveLength(1)
    const unavailable = screen.getByRole('list', { name: 'Hisobga olinmagan omillar' })
    expect(within(unavailable).getByText(/Ombor qoldiqlari/)).toBeTruthy()
    expect(within(unavailable).getByText('Narx kuzatuvlaridagi aksiya belgisi: hodisa davrida kuzatilmagan (manba bermaydi)')).toBeTruthy()
    expect(unavailable.textContent).not.toMatch(/obs\.price_observations/)
  })

  it('maps the API’s expected path in price units, only beside a model’s end point', () => {
    const path = [
      { date: '2026-11-03', observed: 100, expected: 100, expected_low: 100, expected_high: 100, n_obs: 2 },
      { date: '2026-11-05', observed: null, expected: 101.5, expected_low: 98, expected_high: 105, n_obs: 0 },
    ]
    const props = observedExpectedProps({ ...oe(true), expected_path: path })
    // Kept as the API gives it: a missing period stays missing, nothing is interpolated.
    expect(props.expectedPath).toEqual([
      { date: '2026-11-03', value: 100, low: 100, high: 100 },
      { date: '2026-11-05', value: 101.5, low: 98, high: 105 },
    ])
    expect(observedExpectedProps({ ...oe(false), expected_path: path }).expectedPath).toEqual([])
    expect(observedExpectedProps(oe(true)).expectedPath).toEqual([])
  })

  it('states source, frequency, period and as-of, and lists data-quality markers by date, never as prices', () => {
    const marker = (id: string, excluded: boolean) => ({
      date: '2026-11-03',
      observation_id: id,
      entity_id: 'e1',
      reliability_state: excluded ? 'quarantined' : 'accepted_with_limitations',
      excluded,
      label_uz: excluded ? 'Karantinda · masshtab uzilishi' : 'Cheklov bilan qabul qilingan',
      findings: [],
    })
    // Without the additive fields (an older server) nothing is stated and nothing is listed.
    expect(observedExpectedProps(oe(true))).toMatchObject({ disclosure: null, qualityMarkers: [], qualityTotal: 0 })
    const props = observedExpectedProps({
      ...oe(true),
      dataset_id: 'ds-1',
      period: { start: '2026-10-01', end: '2026-11-04' },
      as_of: '2026-11-05',
      quality_markers: [marker('o9', true), marker('o8', false)],
      quality_markers_total: 7,
    })
    expect(props.disclosure).toEqual({ source: 'ds-1', freq: 'day', period: { start: '2026-10-01', end: '2026-11-04' }, asOf: '2026-11-05' })
    const select = vi.fn()
    render(<ObservedExpectedBlock {...props} onSelectPoint={select} />)
    expect(screen.getByText(/3 ta davr · so‘m\/t · manba ds-1 · kunlik · 01\.10\.2026 – 04\.11\.2026 · 05\.11\.2026 holatiga/)).toBeTruthy()
    // Capped by the server: shown of total, and how many were excluded.
    fireEvent.click(screen.getByText('Ma’lumot sifati belgilari (2 / 7, 1 tasi hisobdan chiqarilgan)'))
    const items = within(screen.getByRole('list', { name: 'Ma’lumot sifati belgilari' })).getAllByRole('listitem')
    expect(items[0].textContent).toContain('03.11.2026 · Karantinda · masshtab uzilishi · hisobdan chiqarilgan, narx sifatida chizilmaydi')
    expect(items[1].textContent).not.toContain('hisobdan chiqarilgan')
    fireEvent.click(within(items[0]).getByRole('button', { name: 'Manba qatori' }))
    expect(select).toHaveBeenCalledWith('o9')
  })

  it('draws observed and expected on PriceChart: band edges, the window as an episode, no marker stacked on its edges', () => {
    priceChart.props.length = 0
    const path = [
      { date: '2026-11-03', observed: 104, expected: 104, expected_low: 104, expected_high: 104, n_obs: 1 },
      { date: '2026-11-04', observed: 112, expected: 105, expected_low: 99, expected_high: 111, n_obs: 1 },
    ]
    render(<ObservedExpectedBlock {...observedExpectedProps({ ...oe(true), expected_path: path })} window={{ start: '2026-11-03', end: '2026-11-04' }} />)
    const p = priceChart.props.at(-1) as { series: { id: string; role: string }[]; episodes: unknown[]; markers: unknown[]; decimals: number }
    expect(p.series.map((s) => [s.id, s.role])).toEqual([
      ['observed', 'primary'],
      ['expected', 'expected'],
      ['expected_low', 'expected'],
      ['expected_high', 'expected'],
    ])
    expect(p.episodes).toEqual([{ id: 'window', from: '2026-11-03', to: '2026-11-04', label: 'Hodisa oynasi' }])
    // The event's start marker sits on the window's first day: the shading marks it, no label is stacked there.
    expect(p.markers).toEqual([])
    expect(p.decimals).toBe(2)
  })

  it('states the training as the base period it ends at and its periods, never the event baseline as a start', () => {
    const base = oe(true)
    const model = { kind: 'price_explanation' as const, id: 'e', model_version: 'price_explanation/1.1.0', fit_window: { start: '2026-09-11', end: '2026-09-11' }, diagnostics: { training_rows: 67 } }
    render(<ObservedExpectedBlock {...observedExpectedProps({ ...base, expected: { ...base.expected!, model } })} />)
    expect(screen.getByText(/o‘qitish: bazaviy davr 11\.09\.2026 gacha, 67 davr/)).toBeTruthy()
    expect(screen.queryByText(/moslash/)).toBeNull()
  })

  it('names the model once and states the residual in one line, never as a probability', () => {
    const props = observedExpectedProps(oe(true))
    expect(props.expected?.model).toBe('Narx izohi modeli expl 1.1.0')
    const named = observedExpectedProps({ ...oe(true), expected: { ...oe(true).expected!, model: { kind: 'price_explanation', id: 'e', model_version: 'price_explanation/1.1.0' } } })
    expect(named.expected?.model).toBe('Narx izohi modeli 1.1.0')
    expect(named.expected?.modelRef).toBe('price_explanation/1.1.0')
    const { container } = render(<ObservedExpectedBlock {...props} />)
    expect(screen.getByText(/omillar izohlamagan qism, kelishuv yoki qonunbuzarlik isboti emas/)).toBeTruthy()
    // The interval is named as a prediction interval and explicitly not an event probability; no probability is stated.
    expect(screen.getByText(/95 % bashorat oralig‘i, hodisa ehtimoli emas/)).toBeTruthy()
    expect(container.textContent).not.toMatch(/ehtimol(i|lik)? *[:=]|\d+(,\d+)? *% *ehtimol|\(ehtimol emas\)/)
  })

  it('badges a retrospective row only when the run-level notice does not already cover every row', () => {
    const rows = [row({ hypothesis_id: 'H01', retrospective: true }), row({ hypothesis_id: 'H02', retrospective: false })]
    const retroRun = { ...RUN, retrospective: true, retrospective_reasons_uz: ['kechikkan fayl'] }
    const { rerender } = render(<HypothesisMatrixBlock {...matrixProps({ ...MATRIX, run: retroRun, rows })} filters={false} />)
    const table = () => screen.getByRole('region', { name: 'Gipotezalar jadvali' })
    const badged = () => within(table()).queryAllByText('retrospektiv').map((b) => b.closest('tr')?.querySelector('th')?.textContent ?? '')
    expect(badged()).toHaveLength(1)
    expect(badged()[0]).toMatch(/^H01/)
    rerender(<HypothesisMatrixBlock {...matrixProps({ ...MATRIX, run: retroRun, rows: rows.map((r) => ({ ...r, retrospective: true })) })} filters={false} />)
    expect(badged()).toHaveLength(0)
    expect(screen.getByText('Sabablar (1)')).toBeTruthy()
  })

  it('keeps the history toggle in the request’s action row and opens the history on demand', () => {
    const history = [{ at: '2026-12-01T09:00:00Z', actor: null, from_status: 'proposed' as const, to_status: 'requested' as const, note: 'Xat yuborildi', evidence_id: null }]
    const actions = { ...ACTIONS, evidence_requests: [request({ request_id: 'a', priority_rank: 1, history })] }
    render(<InvestigationActionBlock {...actionProps(actions)} onReview={() => {}} />)
    const item = screen.getByRole('list', { name: 'Dalil so‘rovlari' }).children[0] as HTMLElement
    const toggle = within(item).getByRole('button', { name: 'Tarix (1)' })
    expect(toggle.parentElement).toBe(within(item).getAllByRole('button', { name: 'So‘ralgan' })[0].parentElement)
    expect(within(item).queryByText(/Xat yuborildi/)).toBeNull()
    fireEvent.click(toggle)
    expect(toggle.getAttribute('aria-expanded')).toBe('true')
    expect(within(item).getByText(/Xat yuborildi/)).toBeTruthy()
  })

  const run = (id: string, role: string, freq: 'day' | 'week' = 'week'): RunPathsLike => ({
    run_id: id,
    role,
    freq,
    unit: 'so‘m/birlik',
    interval_label: '95 % replikatsiya oralig‘i (n = 20)',
    data_class: 'simulation_output',
    notes: ['Virtual bozor: prognoz emas.'],
    paths: [
      { product_key: 'sugar', period: '2026-01-05', price_wavg: 100, price_wavg_lo: 98, price_wavg_hi: 102, change_pct: 0, change_pct_lo: 0, change_pct_hi: 0 },
      { product_key: 'sugar', period: '2026-01-12', price_wavg: null, price_wavg_lo: null, price_wavg_hi: null, change_pct: null, change_pct_lo: null, change_pct_hi: null },
      { product_key: 'flour', period: '2026-01-05', price_wavg: 50, price_wavg_lo: 49, price_wavg_hi: 51, change_pct: 0, change_pct_lo: 0, change_pct_hi: 0 },
    ],
  })

  it('maps run paths for one product onto the comparison, change band by default, and refuses mixed frequencies', () => {
    const props = runPathsProps([run('baseline-1', 'baseline'), run('scenario-1', 'scenario')], { productKey: 'sugar' })
    expect(props.x).toBe('date')
    expect(props.unit).toBe('% (bazaviy davrdan)')
    expect(props.series.map((s) => [s.role, s.points.length])).toEqual([
      ['baseline', 2],
      ['scenario', 2],
    ])
    expect(props.series[0].points[1]).toEqual({ x: '2026-01-12', value: null, low: null, high: null })
    expect(runPathsProps([run('b', 'baseline')], { productKey: 'sugar', measure: 'price' }).series[0].points[0]).toEqual({ x: '2026-01-05', value: 100, low: 98, high: 102 })
    expect(() => runPathsProps([run('b', 'baseline', 'day'), run('s', 'scenario', 'week')], { productKey: 'sugar' })).toThrow()
  })

  it('labels every comparison as simulation output and names its band', () => {
    render(<SimulationComparisonBlock {...runPathsProps([run('baseline-1', 'baseline')], { productKey: 'sugar', measure: 'price' })} />)
    expect(screen.getAllByText(/Simulyatsiya/i).length).toBeGreaterThan(0)
    expect(screen.getByRole('img', { name: /Simulyatsiya yo‘llari, so‘m\/birlik/ })).toBeTruthy()
    expect(screen.getByText(/95 % replikatsiya oralig‘i \(n = 20\)/)).toBeTruthy()
    expect(screen.getByText('Virtual bozor: prognoz emas.')).toBeTruthy()
  })

  const ex = (over: Partial<ExplanationLike>): ExplanationLike => ({
    context: { provenance: 'observed_public' },
    event_start: '2026-11-02',
    event_end: '2026-11-16',
    observed_change_pct: 12,
    expected_change_pct: 2,
    residual_change_pct: 9.8,
    prediction_interval: { ci_low: -1, ci_high: 5, level: 0.95 },
    model_version: 'pe-1',
    path: [
      { period: '2026-11-02', observed_log: 0, expected_log: 0, expected_low_log: 0, expected_high_log: 0 },
      { period: '2026-11-09', observed_log: null, expected_log: 0.01, expected_low_log: -0.01, expected_high_log: 0.03 },
      { period: '2026-11-16', observed_log: Math.log(1.12), expected_log: Math.log(1.02), expected_low_log: Math.log(0.99), expected_high_log: Math.log(1.05) },
    ],
    base_price: 10000,
    unit_label: 'so‘m/kg',
    ...over,
  })

  it('converts an explanation path exactly: price level with one unit, else percent from the base; gaps stay gaps', () => {
    const priced = fromExplanation(ex({}))
    expect(priced.unit).toBe('so‘m/kg')
    expect(priced.observed.map((p) => p.value)).toEqual([10000, null, expect.closeTo(11200, 6)])
    expect(priced.expectedPath?.[2]).toEqual({ date: '2026-11-16', value: expect.closeTo(10200, 6), low: expect.closeTo(9900, 6), high: expect.closeTo(10500, 6) })
    expect(priced.expected).toMatchObject({ observedPct: 12, expectedPct: 2, lowPct: -1, highPct: 5, level: 0.95, baseDate: '2026-11-02', endDate: '2026-11-16' })
    const pct = fromExplanation(ex({ unit_label: null }))
    expect(pct.unit).toBe(PERCENT_FROM_BASE)
    expect(pct.observed.map((p) => p.value)).toEqual([0, null, expect.closeTo(12, 9)])
  })

  it('draws nothing expected when the engine reports no valid model', () => {
    const none = fromExplanation(
      ex({
        expected_change_pct: null,
        residual_change_pct: null,
        prediction_interval: null,
        path: [{ period: '2026-11-02', observed_log: 0, expected_log: null, expected_low_log: null, expected_high_log: null }],
      }),
    )
    expect(none.expected).toBeNull()
    expect(none.expectedPath).toBeNull()
    expect(none.expectedUnavailableReason).toMatch(/kutilgan qiymat hisoblanmadi/)
  })

  it('counts the flow from loaded data only, and leaves unknown steps empty', () => {
    const steps = flowSteps({ signals: 1, events: 1, matrix: MATRIX, graph: null, actions: ACTIONS })
    const byId = new Map(steps.map((s) => [s.id, s.count]))
    expect(byId.get('hypotheses')).toBe(MATRIX.rows.length)
    expect(byId.get('tests')).toBeNull()
    expect(byId.get('evidence')).toBeNull()
    const unmet = new Set(MATRIX.rows.flatMap((r) => r.missing_data.filter((m) => !m.met).map((m) => m.requirement_id))).size
    expect(byId.get('missing')).toBe(unmet)
    expect(byId.get('next')).toBe(ACTIONS.evidence_requests.filter((r) => !['accepted', 'rejected', 'not_needed'].includes(r.review_status)).length)
  })

  it('shows records as notes, newest first, with their state', () => {
    const rec = (id: string, at: string, status: AnalystEvidenceOut['status']) =>
      ({ record_id: id, created_at: at, created_by: { id: 'u', display_name: 'Tahlilchi' }, title: `Yozuv ${id}`, note: null, status, withdrawn_reason: status === 'withdrawn' ? 'xato' : null, hypothesis_ids: ['H01'], data_class: 'observed_authorized', verified: false }) as unknown as AnalystEvidenceOut
    render(<NotesBlock notes={notesFromRecords([rec('a', '2026-11-01T10:00:00Z', 'active'), rec('b', '2026-11-02T10:00:00Z', 'withdrawn')])} />)
    const items = screen.getAllByRole('listitem')
    expect(items[0].textContent).toContain('Yozuv b — qaytarib olindi: xato')
    expect(within(items[0]).getByText('Qaytarib olingan')).toBeTruthy()
    expect(items[1].textContent).toContain('Yozuv a')
  })

  it('names each run’s own band, sorts periods and refuses price levels in different units', () => {
    const scenario = { ...run('scenario-1', 'scenario'), interval_label: '95 % replikatsiya oralig‘i (n = 10)', paths: [...run('x', 'scenario').paths].reverse() }
    const props = runPathsProps([run('baseline-1', 'baseline'), scenario], { productKey: 'sugar' })
    expect(props.intervalLabel).toBe('95 % replikatsiya oralig‘i (n = 20); 95 % replikatsiya oralig‘i (n = 10)')
    expect(props.series[1].points.map((p) => p.x)).toEqual(['2026-01-05', '2026-01-12'])
    expect(() => runPathsProps([run('b', 'baseline'), { ...run('s', 'scenario'), unit: 'so‘m/kg' }], { productKey: 'sugar', measure: 'price' })).toThrow()
  })

  const comparison: CounterfactualComparison = {
    paths: [
      { mechanism: 'baseline', run_id: 'run-b', scenario_id: 'sc-b', role: 'baseline', points: [[0, 0], [30, 1]], low: null, high: null, interval_label: null },
      { mechanism: 'cost_shock', run_id: 'run-s', scenario_id: 'sc-s', role: 'scenario', points: [[0, 0], [30, 9]], low: [0, 7], high: [0, 11], interval_label: '95 % replikatsiya oralig‘i (n = 20)' },
      { mechanism: 'collusion', run_id: 'run-c', scenario_id: 'sc-c', role: 'scenario', points: [[0, 0], [30, 4]], low: [0], high: [0], interval_label: '95 % replikatsiya oralig‘i (n = 20)' },
    ],
    fits: [{ mechanism: 'cost_shock', run_id: 'run-s', rmse_pp: 1.25, end_change_diff_pp: -0.5, timing_diff_days: 2, within_tolerance: true }],
    equivalent_groups: [['cost_shock', 'collusion']],
    identification_limited: true,
    note_uz: 'Taqqoslash sababni ko‘rsatmaydi.',
    data_class: 'simulation_output',
    created_at: '2026-11-20T10:00:00Z',
  } as unknown as CounterfactualComparison

  it('maps the counterfactual comparison with each band aligned to its points, and drops a misaligned band', () => {
    const props = counterfactualProps(comparison)
    expect(props.x).toBe('day')
    expect(props.series[1].points).toEqual([
      { x: 0, value: 0, low: 0, high: 0 },
      { x: 30, value: 9, low: 7, high: 11 },
    ])
    expect(props.series[2].points.every((p) => p.low === null && p.high === null)).toBe(true)
    expect(props.intervalLabel).toBe('95 % replikatsiya oralig‘i (n = 20)')
  })

  it('renders the comparison as simulation with the server’s fits, its limits and the band note', () => {
    render(<Comparison result={comparison} />)
    expect(screen.getByText('Taqqoslash sababni ko‘rsatmaydi.')).toBeTruthy()
    expect(screen.getByText('Mexanizmlarni ajratish cheklangan')).toBeTruthy()
    expect(screen.getByRole('img', { name: /Simulyatsiya yo‘llari/ })).toBeTruthy()
    expect(screen.getByText(/Soyali hudud: 95 % replikatsiya oralig‘i \(n = 20\)/)).toBeTruthy()
    const fits = screen.getByRole('region', { name: 'Mexanizmlarning kuzatilgan hodisaga mosligi' })
    expect(within(fits).getByText('1,25')).toBeTruthy()
    expect(screen.getByText(/bularni bir-biridan ajrata olmaydi: cost_shock, collusion/)).toBeTruthy()
  })

  it('lists an evaluation’s reviews newest first by instant, the kind named once', () => {
    const ev = {
      ...EVALUATION,
      reviews: [
        { id: 'r1', kind: 'disputed', note: 'Birinchi', created_by: { id: 'u', display_name: 'A' }, created_at: '2026-11-02T10:00:00+05:00' },
        { id: 'r2', kind: 'note', note: 'Ikkinchi', created_by: { id: 'u', display_name: 'B' }, created_at: '2026-11-02T06:00:00Z' },
      ],
    } as typeof EVALUATION
    render(<NotesBlock notes={notesFromEvaluation(ev)} />)
    const items = screen.getAllByRole('listitem')
    // 06:00Z is later than 10:00+05:00 (05:00Z): it comes first, whatever the strings compare as.
    expect(items.map((li) => li.querySelector('p:nth-of-type(2)')?.textContent)).toEqual(['Ikkinchi', 'Birinchi'])
    expect(within(items[1]).getAllByText('E’tiroz')).toHaveLength(1)
  })

  it('takes the generated ExplanationOut as it is', () => {
    // Compile-time: the generated type (with xray-dna's path, base_price and unit_label) fits the adapter's input.
    const generated: ExplanationLike = explanation(true)
    const props = fromExplanation({ ...generated, path: [{ period: '2026-11-02', observed_log: 0, expected_log: 0, expected_low_log: 0, expected_high_log: 0 }] })
    expect(props.dataClass).toBe(generated.context.provenance)
    expect(props.observed).toHaveLength(1)
  })

  it('falls back to percent from the base without a usable base price', () => {
    expect(fromExplanation(ex({ base_price: null })).unit).toBe(PERCENT_FROM_BASE)
    expect(fromExplanation(ex({ base_price: 0 })).unit).toBe(PERCENT_FROM_BASE)
  })

  it('counts tests and evidence from the run’s graph once it is loaded', () => {
    const steps = new Map(flowSteps({ graph: GRAPH }).map((s) => [s.id, s.count]))
    expect(steps.get('tests')).toBe(GRAPH.nodes.filter((n) => n.ref.node_type === 'analytical_test').length)
    expect(steps.get('evidence')).toBe(GRAPH.evidence.length)
    expect(steps.get('hypotheses')).toBeNull()
  })
})
