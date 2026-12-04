import { describe, expect, it } from 'vitest'
import { SIGNAL, NOTES } from './fixtures.test-helpers'
import { EVENT_LABEL, noteChain, parseQueue, queueParams, queueQuery, signalDrilldown } from './model'

describe('case history', () => {
  it('names in Uzbek every event type the server records on a case', () => {
    const recorded = [
      // investigations/service.py, reports.py and evidence.py
      'created', 'updated', 'status_changed', 'member_set', 'member_removed', 'note_added', 'signal_linked',
      'evidence_added', 'report_requested', 'report_generated',
      // hypotheses/service.py and hypotheses/counterfactual.py
      'hypothesis.event_created', 'hypothesis.run_completed', 'hypothesis.reviewed', 'hypothesis.record_added',
      'hypothesis.record_withdrawn', 'hypothesis.request_reviewed', 'hypothesis.counterfactual_issued',
      'hypothesis.counterfactual_compared',
    ]
    expect(recorded.filter((type) => !EVENT_LABEL[type])).toEqual([])
    expect(Object.keys(EVENT_LABEL).filter((type) => !recorded.includes(type))).toEqual([])
  })
})

describe('queue filters', () => {
  it('defaults to active cases and leaves defaults out of the URL', () => {
    const f = parseQueue(new URLSearchParams())
    expect(f).toEqual({ status: 'active', priority: null, mine: false, q: '', page: 0 })
    expect(queueParams(f).toString()).toBe('')
    expect(queueQuery(f)).toEqual({
      status: ['open', 'in_review', 'awaiting_evidence', 'escalated'],
      priority: undefined,
      assignee: undefined,
      q: undefined,
      limit: 25,
      offset: 0,
    })
  })

  it('round-trips every filter and ignores unknown values', () => {
    const f = parseQueue(new URLSearchParams('status=escalated&priority=high&mine=1&q=shakar&page=2'))
    expect(queueParams(f).toString()).toBe('status=escalated&priority=high&mine=1&q=shakar&page=2')
    expect(queueQuery(f)).toMatchObject({ status: ['escalated'], priority: ['high'], assignee: 'me', offset: 50 })
    const all = parseQueue(new URLSearchParams('status=all&priority=urgent&page=-1'))
    expect(all).toMatchObject({ status: null, priority: null, page: 0 })
    expect(queueQuery(all).status).toBeUndefined()
    expect(parseQueue(new URLSearchParams('status=bogus')).status).toBeNull()
  })
})

describe('notes', () => {
  it('marks a corrected note as superseded by its correction', () => {
    const chain = noteChain(NOTES)
    expect(chain.map((c) => c.supersededBy?.id ?? null)).toEqual(['n-2', null])
  })
})

describe('signal drill-down', () => {
  it('opens the episode and the matrix of a surveillance signal, in evaluation mode for synthetic data', () => {
    const links = signalDrilldown(SIGNAL)
    expect(links.map((l) => l.href)).toEqual([
      '/uzex/E7?dataset=uzex_registry_sample&product=sugar%7E1&price_type=executed&date=2025-03-14&eval=1',
      '/uzex?dataset=uzex_registry_sample&product=sugar%7E1&from=2025-03-03&to=2025-03-14&entity=E7&eval=1',
    ])
  })

  it('has no link for an engine without a workspace view, and no episode without a series', () => {
    expect(signalDrilldown({ ...SIGNAL, engine: 'cartel_screens' })).toEqual([])
    const market = signalDrilldown({ ...SIGNAL, entity_id: null, price_type: null, data_class: 'observed_public' })
    expect(market.map((l) => l.href)).toEqual(['/uzex?dataset=uzex_registry_sample&product=sugar%7E1&from=2025-03-03&to=2025-03-14'])
  })
})
