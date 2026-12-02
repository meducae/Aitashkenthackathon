// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchCalibratedRuns } from './api'
import { BASELINE_RUN, REC, SCENARIO_RUN, stubApi } from './fixtures.test-helpers'
import { isEvaluationRun } from './model'

afterEach(() => vi.unstubAllGlobals())

const setId = REC.parameters.id as string
const [baseline, scenario] = REC.runsCalibrated.items // newest first, as the server lists them
const page = (items: unknown[], total: number, offset: number) => ({ body: { items, total, limit: 1, offset } })

describe('fetchCalibratedRuns (paging until a pair on the active set)', () => {
  it('reads on when a pair is split across pages, then stops', async () => {
    expect([baseline.id, scenario.id]).toEqual([BASELINE_RUN, SCENARIO_RUN])
    const calls = stubApi((call) => {
      const offset = Number(call.url.searchParams.get('offset'))
      return page([REC.runsCalibrated.items[offset]].filter(Boolean), 1000, offset)
    })
    const got = await fetchCalibratedRuns('shakar', undefined, { parameterSetId: setId, pageSize: 1, maxPages: 5 })
    expect(got.items.map((r) => r.id)).toEqual([BASELINE_RUN, SCENARIO_RUN])
    expect(calls.map((c) => c.url.searchParams.get('offset'))).toEqual(['0', '1'])
  })

  it('keeps a run that offset paging repeats on the next page once', async () => {
    const rows = [baseline, baseline, scenario] // a run added meanwhile shifts the baseline onto page 2 as well
    const calls = stubApi((call) => {
      const offset = Number(call.url.searchParams.get('offset'))
      return page([rows[offset]].filter(Boolean), rows.length, offset)
    })
    const got = await fetchCalibratedRuns('shakar', undefined, { parameterSetId: setId, pageSize: 1, maxPages: 5 })
    expect(got.items.map((r) => r.id)).toEqual([BASELINE_RUN, SCENARIO_RUN])
    expect(calls).toHaveLength(3)
  })

  it('stops at the page bound with the server total, so the caller can say the search was cut short', async () => {
    const other = REC.runs.items.filter(isEvaluationRun) // pairs on another set
    stubApi((call) => {
      const offset = Number(call.url.searchParams.get('offset'))
      return page([other[offset % other.length]], 1000, offset)
    })
    const got = await fetchCalibratedRuns('shakar', undefined, { parameterSetId: setId, pageSize: 1, maxPages: 3 })
    expect(got.items).toHaveLength(3)
    expect(got.total).toBe(1000)
  })
})
