// @vitest-environment jsdom
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import '../../design-system/testing/render'
import { AsOf } from './AsOf'
import { checkRow, checkValue, episodeEvidence, versionNumber } from './evidence'
import { EvidencePanel } from './EvidencePanel'
import type { FreshnessOut, LineageOut } from './sourcesApi'

const FILE = { file_id: 'f1', name: 'synthetic-series-v1.csv', sha256: '5e1f0001'.padEnd(64, '0'), bytes: 2048, rows: 40, origin_ref: null }

function lineage(date: string, value: string, rawPrice: string, line: number, finished = '2026-12-02T08:35:00Z'): LineageOut {
  return {
    dataset_id: 'uzex_monitoring',
    data_class: 'observed_public',
    observation_id: `2374:${date}:range_max:range_max`,
    table: 'obs.price_observations',
    obs_date: date,
    entity_label: 'Xorazm Shakar',
    product_key: 'sugar~99742f62',
    price_type: 'range_max',
    value,
    unit_label: 'so‘m/t',
    reliability_state: 'accepted',
    file: FILE,
    line,
    ingestion_runs: [{ id: 'r1', status: 'succeeded', mode: 'full', started_at: null, finished_at: finished }],
    raw: { sana: date, narx: rawPrice, manba: 'https://uzex.uz/home/monitoring?contractid=2374' },
    snapshot_id: 'snp_1',
  }
}

const EPISODE = {
  before_date: '2024-07-19',
  end_date: '2024-07-22',
  before_price: '13260000.0000',
  end_price: '13265000.0000',
  cumulative_pct: 0.0377,
  rule_version: 'price_episode v2',
}
const FORMAT = { price: (v: string) => String(Number(v)), percent: (v: number) => `${v.toFixed(2)}%` }

describe('evidence', () => {
  it('checks a stored value against its raw row price', () => {
    expect(checkValue('13265000.0000', '13265000.00')).toBe('match')
    expect(checkValue('13265000.0000', '13260000.00')).toBe('mismatch')
    expect(checkValue(null, '1')).toBe('unchecked')
    expect(checkValue('1', null)).toBe('unchecked')
    // A raw row of another day does not support the observation, whatever its price.
    expect(checkRow('2024-07-05', '12860000.0000', { sana: '2024-07-08', narx: '12860000.00' })).toBe('mismatch')
    expect(checkRow('2024-07-05', '12860000.0000', { sana: '2024-07-05', narx: '12860000.00' })).toBe('match')
  })

  it('builds the evidence of an episode: one source per file, rows in date order with roles, the formula', () => {
    const ev = episodeEvidence(
      EPISODE,
      [lineage('2024-07-22', '13265000.0000', '13260000.00', 342), lineage('2024-07-19', '13260000.0000', '13260000.00', 344)],
      'https://www.uzex.uz',
      FORMAT,
    )
    expect(ev.sources).toEqual([
      {
        file_name: 'synthetic-series-v1.csv',
        sha256: FILE.sha256,
        bytes: 2048,
        rows: 40,
        url: 'https://uzex.uz/home/monitoring?contractid=2374',
        retrieved_at: '2026-12-02T08:35:00Z',
      },
    ])
    expect(ev.rows.map((r) => [r.date, r.role, r.line, r.check])).toEqual([
      ['2024-07-19', 'before', 344, 'match'],
      ['2024-07-22', 'end', 342, 'mismatch'],
    ])
    // Labelled as the episode's total, so it is not read as the page's one-day move.
    expect(ev.formula).toBe('Epizod jami R, 19.07.2024 → 22.07.2024: R = 100 × (13265000 / 13260000 − 1) = 0.04%')
    expect(ev.method).toEqual({ id: 'price_episode', version: 'price_episode v2' })
  })

  it('shows sources, rows and a visible warning when a row does not match its raw line', () => {
    const ev = episodeEvidence(
      EPISODE,
      [lineage('2024-07-19', '13260000.0000', '13260000.00', 344), lineage('2024-07-22', '13265000.0000', '13260000.00', 342)],
      null,
      FORMAT,
    )
    render(
      <MemoryRouter>
        <EvidencePanel id="dalil" evidence={ev} isPending={false} error={null} onRetry={() => {}} />
      </MemoryRouter>,
    )
    const panel = screen.getByRole('region', { name: 'Manba dalillari' })
    expect(within(panel).getByText(/synthetic-series-v1\.csv · 40 qator/)).toBeTruthy()
    expect(within(panel).getByText(FILE.sha256)).toBeTruthy()
    expect(within(panel).getByRole('link', { name: /Manba sahifasi/ }).getAttribute('href')).toBe('https://uzex.uz/home/monitoring?contractid=2374')
    expect(within(panel).getByText('Manba qatori mos kelmaydi')).toBeTruthy()
    expect(within(panel).getByText(/mos emas: xom/)).toBeTruthy()
    expect(within(panel).getByText('R = 100 × (13265000 / 13260000 − 1) = 0.04%', { exact: false })).toBeTruthy()
    // The rule version is its number; the full method id and version are in the tooltip.
    const version = within(panel).getByText('qoida versiyasi price_episode v2')
    expect(version.getAttribute('title')).toBe('price_episode@price_episode v2')
    // The row's own source URL is shown as the source link, not repeated in the raw row text.
    expect(panel.textContent).not.toMatch(/manba=https/)
  })
})

describe('versionNumber', () => {
  it('keeps the number of a model version and leaves a plain version as it is', () => {
    expect(versionNumber('market_dna/1.1.0')).toBe('1.1.0')
    expect(versionNumber('3')).toBe('3')
  })
})

describe('AsOf', () => {
  const fresh = { source_id: 'x', expected_cadence: 'P1D', status: 'fresh', last_received_at: null, last_success_at: null, data_coverage_end: '2026-12-01', age_days: 1 } as FreshnessOut
  it('states the date and flags a stale source', () => {
    const { rerender } = render(<AsOf date="2026-12-01" freshness={fresh} />)
    expect(screen.getByText('holati: 01.12.2026')).toBeTruthy()
    expect(screen.queryByText('eskirgan')).toBeNull()
    rerender(<AsOf date="2024-12-26" freshness={{ ...fresh, status: 'stale', data_coverage_end: '2024-12-26', age_days: 706 }} />)
    expect(screen.getByText('holati: 26.12.2024')).toBeTruthy()
    expect(screen.getByText('eskirgan')).toBeTruthy()
  })
})
