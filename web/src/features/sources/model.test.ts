import { describe, expect, it } from 'vitest'
import {
  RUN_STATUS,
  countsInOrder,
  driftText,
  formatParameterValue,
  freshnessText,
  look,
  parseRunFilters,
  runSummary,
  sharedNotes,
} from './model'

describe('runSummary', () => {
  it('summarises a file ingestion by rows', () => {
    expect(runSummary({ read: 1765, accepted: 1764, rejected: 1, duplicates: 0 })).toBe('1\u202f765 qator · 1\u202f764 qabul · 1 rad')
  })
  it('says a re-upload of stored bytes changed nothing', () => {
    expect(runSummary({ skipped: 1 })).toBe('Takroriy fayl: hech narsa o‘zgarmadi')
  })
  it('summarises a live refresh by requests and new files', () => {
    expect(runSummary({ availability: { requests: 12, failed: 1, robots_disallowed: 1 }, new_files: 3, duplicates: 2 })).toBe(
      '12 so‘rov · 2 muvaffaqiyatsiz · 3 yangi fayl · 2 takror',
    )
  })
  it('shows a dash when the run reported nothing countable', () => {
    expect(runSummary({})).toBe('—')
    expect(runSummary(null)).toBe('—')
  })
})

describe('driftText', () => {
  it('names missing and unexpected columns and a reorder', () => {
    expect(driftText({ missing: ['Rate'], unexpected: ['CcyNm_XX'], reordered: true })).toBe(
      'yo‘q ustunlar: Rate; kutilmagan ustunlar: CcyNm_XX; ustunlar tartibi o‘zgargan',
    )
  })
  it('is null when the header matches', () => {
    expect(driftText({ missing: [], unexpected: [], reordered: false })).toBeNull()
    expect(driftText(null)).toBeNull()
  })
})

describe('formatParameterValue', () => {
  it('keeps only the decimals a value has', () => {
    expect(formatParameterValue(12700)).toBe('12\u202f700')
    expect(formatParameterValue(0.25)).toBe('0,25')
    expect(formatParameterValue(null)).toBe('—')
    expect(formatParameterValue('scenario')).toBe('scenario')
    expect(formatParameterValue(1.5e-7)).toBe('1,50e-7')
  })
})

describe('freshnessText', () => {
  it('gives the coverage end, its age and the cadence', () => {
    expect(freshnessText({ data_coverage_end: '2024-07-10', age_days: 875, expected_cadence: 'P1D' })).toBe(
      '10.07.2024 gacha · 875 kun oldin · kunlik',
    )
  })
  it('gives only the expected cadence when there is no data', () => {
    expect(freshnessText({ data_coverage_end: null, age_days: null, expected_cadence: 'P1M' })).toBe('Kutilgan davriylik: oylik')
  })
})

describe('lookups and lists', () => {
  it('falls back to the raw value for an unknown status', () => {
    expect(look(RUN_STATUS, 'succeeded').label).toBe('Muvaffaqiyatli')
    expect(look(RUN_STATUS, 'mystery')).toMatchObject({ label: 'mystery', tone: 'neutral' })
  })
  it('orders counts by the label table, unknown keys last', () => {
    expect(countsInOrder({ zeta: 1, quarantined: 2, accepted: 5 }, { accepted: 'Qabul', quarantined: 'Karantin' })).toEqual([
      { key: 'accepted', label: 'Qabul', count: 5 },
      { key: 'quarantined', label: 'Karantin', count: 2 },
      { key: 'zeta', label: 'zeta', count: 1 },
    ])
  })
  it('finds notes shared by several sources', () => {
    expect(sharedNotes([{ integration_note: 'a' }, { integration_note: 'a' }, { integration_note: 'b' }, { integration_note: null }])).toEqual(['a'])
  })
  it('reads run filters from the URL and rejects a malformed offset', () => {
    expect(parseRunFilters(new URLSearchParams('source=cbu_rates&offset=25'))).toEqual({ source: 'cbu_rates', status: null, offset: 25 })
    expect(parseRunFilters(new URLSearchParams('offset=-3'))).toEqual({ source: null, status: null, offset: 0 })
    expect(parseRunFilters(new URLSearchParams('offset=x'))).toEqual({ source: null, status: null, offset: 0 })
    expect(parseRunFilters(new URLSearchParams('status=failed'))).toMatchObject({ status: 'failed' })
    expect(parseRunFilters(new URLSearchParams('status=nonsense'))).toMatchObject({ status: null })
  })
})
