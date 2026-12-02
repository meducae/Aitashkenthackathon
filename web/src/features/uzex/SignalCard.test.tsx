// @vitest-environment jsdom
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import '../../design-system/testing/render'
import { signal } from './fixtures.test-helpers'
import { SignalCard } from './SignalCard'

const ids = Array.from({ length: 10 }, (_, i) => `17065:2024-04-${String(i + 10)}:range_min`)

describe('SignalCard', () => {
  it('shows the evidence count and the first ids, and every id on request', () => {
    render(<SignalCard signal={signal({ evidence_observation_ids: ids })} showEvidence />)
    const line = screen.getByText(/Dalil qatorlari \(10\)/)
    expect(line.textContent).toContain(ids[5])
    expect(line.textContent).not.toContain(ids[6])
    fireEvent.click(screen.getByRole('button', { name: 'Barchasini ko‘rsatish (10)' }))
    expect(screen.getByText(/Dalil qatorlari \(10\)/).textContent).toContain(ids[9])
    fireEvent.click(screen.getByRole('button', { name: 'Qisqartirish' }))
    expect(screen.getByText(/Dalil qatorlari \(10\)/).textContent).not.toContain(ids[9])
  })

  it('shows no toggle for a short list and keeps an upload\'s line ranges as given', () => {
    const { unmount } = render(<SignalCard signal={signal({ evidence_observation_ids: ids.slice(0, 3) })} showEvidence />)
    expect(screen.getByText(/Dalil qatorlari \(3\)/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: /Barchasini/ })).toBeNull()
    unmount()
    render(<SignalCard signal={signal({ evidence_observation_ids: ids })} lineage="3–7, 12" />)
    expect(screen.getByText('3–7, 12')).toBeTruthy()
    expect(screen.queryByText(/Dalil qatorlari \(/)).toBeNull()
  })
})
