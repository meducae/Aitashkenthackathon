// @vitest-environment jsdom
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import '../../design-system/testing/render'
import { signal } from './fixtures.test-helpers'
import { SignalCard } from './SignalCard'

const ids = Array.from({ length: 10 }, (_, i) => `17065:2024-04-${String(i + 10)}:range_min`)

describe('SignalCard', () => {
  it('shows the evidence count in words and the observation ids only on request (directive 14 §15)', () => {
    render(<SignalCard signal={signal({ evidence_observation_ids: ids })} showEvidence />)
    const line = screen.getByText(/Dalil qatorlari: 10 ta kuzatuv/)
    expect(line.textContent).not.toContain(ids[0])
    fireEvent.click(screen.getByRole('button', { name: 'Kuzatuv identifikatorlari' }))
    expect(screen.getByText(/Dalil qatorlari: 10 ta kuzatuv/).textContent).toContain(ids[9])
    fireEvent.click(screen.getByRole('button', { name: 'Identifikatorlarni yashirish' }))
    expect(screen.getByText(/Dalil qatorlari: 10 ta kuzatuv/).textContent).not.toContain(ids[0])
  })

  it('names the rule, the keys and the coded values in Uzbek, and keeps an unknown key as its code', () => {
    render(
      <SignalCard
        signal={signal({
          kind: 'persistent_price_increase',
          observed: { cumulative_pct: 4.154, status: 'ongoing', episode_mode: 'strict', new_key: 2 },
          threshold: { min_increases: 3 },
          data_quality: { calendar_basis: 'weekday_rule' },
        })}
      />,
    )
    expect(screen.getByText(/^Barqaror narx o‘sishi · /)).toBeTruthy()
    expect(screen.queryByText('persistent_price_increase')).toBeNull()
    const term = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling?.textContent
    expect(term('Jami o‘sish R, %')).toBe('4,154')
    expect(term('Holat')).toBe('Davom etmoqda')
    expect(term('Epizod rejimi')).toBe('Qat’iy')
    expect(term('Eng kam o‘sishlar soni')).toBe('3')
    expect(term('Savdo kalendari asosi')).toBe('dushanba–juma va kuzatilgan kunlar')
    expect(term('new_key')).toBe('2')
    expect(screen.getByText('Ma’lumot sifati')).toBeTruthy()
  })

  it('says when a signal cites no observation and keeps an upload\'s line ranges as given', () => {
    const { unmount } = render(<SignalCard signal={signal({ evidence_observation_ids: [] })} showEvidence />)
    expect(screen.getByText('Dalil qatorlari: –')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Kuzatuv identifikatorlari' })).toBeNull()
    unmount()
    render(<SignalCard signal={signal({ evidence_observation_ids: ids })} lineage="3–7, 12" />)
    expect(screen.getByText('3–7, 12')).toBeTruthy()
    expect(screen.queryByText(/ta kuzatuv/)).toBeNull()
  })
})
